import unittest
import torch
from tiled import tiled_attention
from reference import attention

class Tiled(unittest.TestCase):
    def test_dense_equivalence(self):
        torch.manual_seed(91)
        for d in (16,64,128):
            for l,n,start in ((17,33,0),(1,33,32),(5,33,28),(32,32,0)):
                for causal in (True,False):
                    with self.subTest(d=d,l=l,causal=causal):
                        q=torch.randn(2,4,l,d)
                        k=torch.randn(2,2,n,d)
                        v=torch.randn_like(k)
                        actual,trace=tiled_attention(q,k,v,causal=causal,query_start=start,valid_kv=[n,0])
                        expected=attention(q,k,v,causal=causal,query_start=start,valid_kv=[n,0])
                        torch.testing.assert_close(actual,expected,atol=3e-6,rtol=3e-5)
                        self.assertLessEqual(trace['max_score_elements'],256)
                        self.assertEqual(trace['score_slices'],trace['score_finalizes']*(d//16))
                        self.assertEqual(trace['fpga_calls'],0)

    def test_no_softmax_between_dimension_slices(self):
        # Cancellation across slices: per-slice normalization gives wrong output.
        q=torch.ones(1,1,1,64)
        k=torch.zeros(1,1,17,64)
        k[:,:,:8,:16]=10
        k[:,:,:8,16:32]=-10
        v=torch.arange(17.).reshape(1,1,17,1).expand_as(k)
        out,_=tiled_attention(q,k,v,query_start=16)
        torch.testing.assert_close(out,torch.full_like(out,8))

    def test_online_rescale_large_scores(self):
        q=torch.ones(1,1,3,64)*10
        k=torch.zeros(1,1,33,64)
        k[:,:,16:32]=1
        k[:,:,32:]=2
        v=torch.randn_like(k)
        out,_=tiled_attention(q,k,v,causal=False)
        torch.testing.assert_close(out,attention(q,k,v,causal=False))
        self.assertTrue(torch.isfinite(out).all())

if __name__=='__main__':
    torch.set_num_threads(1)
    unittest.main()
