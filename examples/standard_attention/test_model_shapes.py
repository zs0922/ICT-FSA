"""Synthetic QKV at target model head shapes; not model/weight execution."""
import unittest
import torch
from tiled import tiled_attention

class ModelShapes(unittest.TestCase):
    def test_target_head_shapes(self):
        torch.manual_seed(203)
        for name, h, hk, d in (("llama32_1b",32,8,64),
                               ("qwen3_06b",16,8,128),
                               ("deepseek_distill_qwen15b",12,2,128)):
            for qlen, kvlen, start in ((33,33,0),(1,65,64),(17,65,48)):
                with self.subTest(model=name,qlen=qlen,kvlen=kvlen):
                    q=torch.randn(1,h,qlen,d)
                    k=torch.randn(1,hk,kvlen,d)
                    v=torch.randn_like(k)
                    actual,trace=tiled_attention(q,k,v,query_start=start)
                    mask=torch.arange(kvlen)[None,:] <= (start+torch.arange(qlen))[:,None]
                    expected=torch.nn.functional.scaled_dot_product_attention(
                        q,k.repeat_interleave(h//hk,1),v.repeat_interleave(h//hk,1),
                        attn_mask=mask,dropout_p=0.0)
                    torch.testing.assert_close(actual,expected,atol=3e-6,rtol=3e-5)
                    self.assertEqual(trace['fpga_calls'],0)
                    self.assertEqual(trace['max_score_elements'] <=256,True)

if __name__=='__main__':
    torch.set_num_threads(1)
    unittest.main()
