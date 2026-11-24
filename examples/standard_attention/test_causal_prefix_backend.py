"""Opt-in scheduling candidate: software transport only, not FPGA acceptance."""
import unittest
import torch
from backend import AttentionBackend
from test_backend import EmulatedTransport

class PrefixBackendTests(unittest.TestCase):
    def test_full_and_prefix_schedules(self):
        torch.set_num_threads(2);torch.manual_seed(29)
        for dim in (16,64,128):
            for nq,nk,start in ((17,33,0),(33,64,3),(1,33,32),(7,19,32),(3,0,0)):
                for causal in (False,True):
                    with self.subTest(dim=dim,nq=nq,nk=nk,start=start,causal=causal):
                        q=torch.randint(-8,9,(nq,dim)).half()/8
                        k=torch.randint(-8,9,(nk,dim)).half()/8
                        v=torch.randint(-8,9,(nk,dim)).float()/8
                        outputs=[];traces=[]
                        for enabled in (False,True):
                            b=AttentionBackend(EmulatedTransport(),workspace_base=0,workspace_limit=24576,causal_prefix=enabled)
                            out,t=b.attention(q,k,v,query_start=start,causal=causal);outputs.append(out);traces.append(t)
                        torch.testing.assert_close(outputs[0],outputs[1],rtol=2e-5,atol=2e-6)
                        want=sum(max(1,((min(nk,start+qi+min(16,nq-qi)) if causal else nk)+15)//16) for qi in range(0,nq,16))
                        self.assertEqual(traces[1]['completed_tiles'],want)
                        self.assertEqual(traces[0]['downloaded_bytes'],traces[1]['downloaded_bytes'])
                        self.assertEqual(traces[1]['submitted_tiles'],want)

    def test_group_mutation_and_invalid_omitted_tail(self):
        torch.manual_seed(31)
        q=torch.randint(-8,9,(2,4,17,64)).half()/8
        k=torch.randint(-8,9,(2,2,49,64)).half()/8
        v=torch.randint(-8,9,(2,2,49,64)).float()/8
        t=EmulatedTransport();b=AttentionBackend(t,workspace_base=0,workspace_limit=24576,causal_prefix=True)
        for _ in range(2):
            a,trace=b.grouped_attention(q,k,v)
            full=AttentionBackend(EmulatedTransport(),workspace_base=0,workspace_limit=24576)
            expected,_=full.grouped_attention(q,k,v)
            torch.testing.assert_close(a,expected,rtol=2e-5,atol=2e-6)
            self.assertEqual(trace['completed_tiles'],24)
            k.neg_();v.add_(.125)
        before=t.uploads;k[0,0,-1,0]=float('nan')
        with self.assertRaises(ValueError):b.grouped_attention(q,k,v)
        self.assertEqual(t.uploads,before)
        # Single-head API must also validate future data omitted by the schedule.
        with self.assertRaises(ValueError):b.attention(q[0,0],k[0,0],v[0,0])
        self.assertEqual(t.uploads,before)

if __name__=='__main__':unittest.main()
