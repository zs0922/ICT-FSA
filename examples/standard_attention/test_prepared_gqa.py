"""Prepared GQA must preserve exact device bytes, validation and invocation scope."""
import unittest
from unittest.mock import patch
import torch
import backend
from backend import AttentionBackend
from test_backend import EmulatedTransport
from qk_layout import pack_qk


def legacy_bytes(q,k):
    dim=q.shape[1];qp=torch.zeros(16,dim,dtype=torch.float16);kp=qp.clone()
    qp[:len(q)]=q;kp[:len(k)]=k
    return torch.stack([torch.cat((qp.flip(0)[:,i:i+16],kp[:,i:i+16])) for i in range(0,dim,16)]).contiguous().numpy().astype('<f2',copy=False).tobytes()

class RecordingTransport(EmulatedTransport):
    def __init__(self):super().__init__();self.payloads=[]
    def upload(self,addr,data):self.payloads.append((addr,data));super().upload(addr,data)

class Tests(unittest.TestCase):
    def test_vector_layout_matches_legacy_bits(self):
        torch.manual_seed(81)
        for d in (16,64,128):
            for nq,nk in ((0,0),(1,16),(16,1),(7,13),(16,16)):
                q=(torch.randint(-16,17,(nq,d*2)).half()/8)[:,::2]
                k=(torch.randint(-16,17,(nk,d*2)).half()/8)[:,::2]
                if nq:q[0,0]=-0.
                self.assertEqual(pack_qk(q,k).payload,legacy_bytes(q,k))

    def test_group_bytes_reuse_and_mutation(self):
        torch.manual_seed(5)
        q=torch.randint(-8,9,(2,6,17,64)).half()/8
        k=torch.randint(-8,9,(2,2,19,64)).half()/8
        v=torch.randint(-8,9,(2,2,19,64)).float()/8
        t=RecordingTransport();b=AttentionBackend(t,workspace_base=0,workspace_limit=24576)
        for iteration in range(2):
            with patch('backend.pack_values',wraps=backend.pack_values) as pv:
                result,trace=b.grouped_attention(q,k,v,causal=False)
                self.assertEqual(pv.call_count,4) # two batches, two unique KV heads
            expected=[]
            for bi in range(2):
                for head in range(6):
                    for qi in (0,16):
                        for ki in (0,16):expected.append(legacy_bytes(q[bi,head,qi:qi+16],k[bi,head//3,ki:ki+16]))
            self.assertEqual([data for addr,data in t.payloads if addr==0],expected)
            ref=torch.nn.functional.scaled_dot_product_attention(q.float(),k.float().repeat_interleave(3,1),v.repeat_interleave(3,1))
            torch.testing.assert_close(result,ref,atol=2e-6,rtol=2e-5)
            self.assertEqual(trace['completed_tiles'],48)
            k.neg_();v.add_(.125);t.payloads.clear() # no cache reuse after mutation

    def test_empty_kv_and_late_invalid(self):
        q=torch.ones(1,4,3,128,dtype=torch.float16)
        k=torch.empty(1,2,0,128,dtype=torch.float16);v=torch.empty(1,2,0,128)
        t=RecordingTransport();b=AttentionBackend(t,workspace_base=0,workspace_limit=24576)
        out,_=b.grouped_attention(q,k,v);self.assertEqual(out.count_nonzero(),0)
        t.payloads.clear();q[0,-1,-1,0]=float('nan')
        with self.assertRaises(ValueError):b.grouped_attention(q,k,v)
        self.assertEqual(t.payloads,[])

if __name__=='__main__':
    torch.set_num_threads(1);unittest.main()
