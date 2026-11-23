import unittest
import torch
from reference import attention, require_current_fpga_support


class Semantics(unittest.TestCase):
    def test_sdpa_equivalence(self):
        torch.manual_seed(17)
        for d in (16, 64, 128):
            for h, hk in ((4, 1), (4, 2), (4, 4)):
                for l, n, start in ((17, 17, 0), (1, 19, 18), (3, 19, 16)):
                    with self.subTest(d=d, h=h, hk=hk, l=l, n=n):
                        q = torch.randn(2,h,l,d)
                        k = torch.randn(2,hk,n,d)
                        v = torch.randn_like(k)
                        keep = torch.arange(n)[None,:] <= start + torch.arange(l)[:,None]
                        expected = torch.nn.functional.scaled_dot_product_attention(
                            q, k.repeat_interleave(h//hk, 1), v.repeat_interleave(h//hk, 1),
                            attn_mask=keep, dropout_p=0.0)
                        torch.testing.assert_close(attention(q,k,v,query_start=start), expected,
                                                   atol=2e-6, rtol=2e-5)

    def test_future_invariance(self):
        torch.manual_seed(3)
        q,k,v = [torch.randn(1,2,17,64) for _ in range(3)]
        baseline = attention(q,k,v)
        k[:,:,8:] = 100
        v[:,:,8:] = -100
        torch.testing.assert_close(attention(q,k,v)[:,:,:8], baseline[:,:,:8])

    def test_padding_and_empty_row(self):
        q,k,v = [torch.randn(2,2,17,64) for _ in range(3)]
        result = attention(q,k,v,valid_kv=[5,0],causal=False)
        torch.testing.assert_close(result[0:1], attention(q[0:1],k[0:1,:,:5],v[0:1,:,:5],causal=False))
        self.assertEqual(torch.count_nonzero(result[1]).item(), 0)

    def test_decode_sees_history(self):
        q = torch.zeros(1,1,1,64)
        k = torch.zeros(1,1,19,64)
        v = torch.arange(19.).view(1,1,19,1).expand_as(k)
        torch.testing.assert_close(attention(q,k,v,query_start=18), torch.full_like(q,9))

    def test_fpga_does_not_fallback(self):
        x = torch.zeros(1,1,16,128)
        with self.assertRaises(NotImplementedError):
            require_current_fpga_support(x,x,x)
        with self.assertRaises(NotImplementedError):
            require_current_fpga_support(x,x,x,causal=False)


if __name__ == '__main__':
    torch.set_num_threads(1)
    unittest.main()
