"""Model-shaped protocol emulation; no weights, RTL or FPGA claims."""
import unittest
import torch
from backend import AttentionBackend
from backend_cache import BackendKVCache
from test_backend import EmulatedTransport

class Tests(unittest.TestCase):
    def backend(self):
        t=EmulatedTransport();return t,AttentionBackend(t,workspace_base=0,workspace_limit=24576)
    def inputs(self,b,h,hk,n,d):
        return (torch.randint(-8,9,(b,h,n,d)).half()/8,
                torch.randint(-8,9,(b,hk,n,d)).half()/8,
                torch.randint(-8,9,(b,hk,n,d)).float()/8)
    def reference(self,q,k,v,start):
        h=q.shape[1]//k.shape[1]
        mask=torch.arange(k.shape[2])[None,:]<=start+torch.arange(q.shape[2])[:,None]
        return torch.nn.functional.scaled_dot_product_attention(q.float(),k.float().repeat_interleave(h,1),v.repeat_interleave(h,1),attn_mask=mask)
    def test_target_gqa_shapes(self):
        torch.manual_seed(19)
        for h,hk,d in ((32,8,64),(16,8,128),(12,2,128)):
            t,b=self.backend();q,k,v=self.inputs(1,h,hk,17,d)
            out,tr=b.grouped_attention(q,k,v)
            torch.testing.assert_close(out,self.reference(q,k,v,0),atol=2e-6,rtol=2e-5)
            self.assertEqual(tr['completed_tiles'],h*4)
            self.assertEqual(tr['execution'],'software-protocol-emulation')
    def test_layer_prefill_decode(self):
        t,b=self.backend();cache=BackendKVCache(b,layers=2,batch=2,q_heads=4,kv_heads=2,head_dim=64,capacity=32)
        histories=[None,None]
        for start,n in ((0,17),(17,1),(18,2)):
            for layer in range(2):
                q,k,v=self.inputs(2,4,2,n,64)
                old=histories[layer]
                fullk=k.clone() if old is None else torch.cat((old[0],k),2)
                fullv=v.clone() if old is None else torch.cat((old[1],v),2)
                out,tr=cache.append_and_attend(layer,q,k,v,query_start=start)
                torch.testing.assert_close(out,self.reference(q,fullk,fullv,start),atol=2e-6,rtol=2e-5)
                self.assertEqual(cache.length(layer),start+n)
                histories[layer]=(fullk,fullv)
                k.zero_();v.zero_() # caller mutation must not change committed cache
        for layer in range(2):
            torch.testing.assert_close(cache.cache[layer][0],histories[layer][0])
    def test_late_head_invalid_before_io(self):
        t,b=self.backend();q,k,v=self.inputs(2,4,2,17,64);v[-1,-1,-1,0]=float('nan')
        with self.assertRaises(ValueError):b.grouped_attention(q,k,v)
        self.assertEqual(t.uploads,0)
    def test_failure_retains_cache_and_poison(self):
        t,b=self.backend();cache=BackendKVCache(b,layers=1,batch=1,q_heads=4,kv_heads=2,head_dim=16,capacity=32)
        q,k,v=self.inputs(1,4,2,16,16);cache.append_and_attend(0,q,k,v,query_start=0)
        old=cache.cache[0][0].clone();upload=t.upload
        def fail(address,data):
            if t.starts>=6:raise OSError('failure after some heads completed')
            upload(address,data)
        t.upload=fail
        q,k,v=self.inputs(1,4,2,1,16)
        with self.assertRaises(OSError):cache.append_and_attend(0,q,k,v,query_start=16)
        self.assertEqual(cache.length(0),16)
        torch.testing.assert_close(cache.cache[0][0],old)
        self.assertTrue(cache.poisoned);self.assertTrue(b.poisoned)
        with self.assertRaises(RuntimeError):cache.append_and_attend(0,q,k,v,query_start=16)
    def test_capacity_and_position_no_io(self):
        t,b=self.backend();cache=BackendKVCache(b,layers=1,batch=1,q_heads=4,kv_heads=2,head_dim=16,capacity=16)
        q,k,v=self.inputs(1,4,2,17,16)
        with self.assertRaises(ValueError):cache.append_and_attend(0,q,k,v,query_start=0)
        with self.assertRaises(ValueError):cache.append_and_attend(0,q[:,:,:1],k[:,:,:1],v[:,:,:1],query_start=1)
        self.assertEqual(t.uploads,0);self.assertFalse(cache.poisoned)

if __name__=='__main__':
    torch.set_num_threads(1)
    unittest.main()
