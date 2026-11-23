"""CPU semantic tests; these do not certify an FPGA implementation."""
import unittest
from unittest.mock import patch
import torch
from kv_cache import ReferenceKVCache
from reference import attention


class CacheTests(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(41)
        torch.set_num_threads(1)

    def cache(self, **kwargs):
        config = dict(layers=2, batch=2, q_heads=4, kv_heads=2, head_dim=64, capacity=17)
        config.update(kwargs)
        return ReferenceKVCache(**config)

    def tensors(self, n, d=64, h=4, hk=2):
        return (torch.randn(2, h, n, d), torch.randn(2, hk, n, d), torch.randn(2, hk, n, d))

    def test_prefill_and_decode_matches_full_sequence(self):
        # Covers d64/d128, MHA/GQA/MQA, prefill and chunked prefill.
        for d in (64, 128):
            for h, hk in ((4, 4), (4, 2), (4, 1)):
                for chunks in ((9, 1, 1, 1, 1, 1, 1, 1, 1), (3, 6, 4, 1, 3)):
                    with self.subTest(d=d, heads=(h, hk), chunks=chunks):
                        cache = self.cache(head_dim=d, q_heads=h, kv_heads=hk)
                        q, k, v = self.tensors(17, d, h, hk)
                        full = attention(q, k, v, causal=True)
                        start, outputs = 0, []
                        for n in chunks:
                            outputs.append(cache.append_and_attend(0, q[:, :, start:start+n], k[:, :, start:start+n], v[:, :, start:start+n], query_start=start))
                            start += n
                        torch.testing.assert_close(torch.cat(outputs, 2), full, atol=2e-6, rtol=2e-5)
                        self.assertEqual(cache.length(0), 17)
                        self.assertEqual(cache.fpga_calls, 0)

    def test_layer_isolation_and_clear_reuse(self):
        cache = self.cache()
        a, b = self.tensors(5), self.tensors(3)
        cache.append_and_attend(0, *a, query_start=0)
        cache.append_and_attend(1, *b, query_start=0)
        saved = cache.snapshot(1)
        cache.clear(0)
        self.assertEqual(cache.length(0), 0)
        self.assertEqual(cache.length(1), 3)
        for x, y in zip(saved, cache.snapshot(1)):
            torch.testing.assert_close(x, y, rtol=0, atol=0)
        torch.testing.assert_close(cache.append_and_attend(0, *a, query_start=0), attention(*a))
        cache.clear()
        self.assertEqual([cache.length(i) for i in range(2)], [0, 0])

    def test_no_aliasing(self):
        cache = self.cache()
        q, k, v = self.tensors(3)
        cache.append_and_attend(0, q, k, v, query_start=0)
        saved = cache.snapshot(0)
        k.zero_(); v.zero_()
        snapshot = cache.snapshot(0)
        snapshot[0].zero_()
        for x, y in zip(saved, cache.snapshot(0)):
            torch.testing.assert_close(x, y, rtol=0, atol=0)

    def test_invalid_append_is_atomic(self):
        cache = self.cache(capacity=4)
        cache.append_and_attend(0, *self.tensors(3), query_start=0)
        saved = cache.snapshot(0)
        q, k, v = self.tensors(1)
        bad = q.clone(); bad[0, 0, 0, 0] = float('nan')
        cases = [(q,k,v,0,None), (q,k,v,4,None), (q,k,v,True,None),
                 (bad,k,v,3,None), (q,k.double(),v,3,None),
                 (q,k,v,3,float('inf')), (q,k[:,:1],v,3,None),
                 (*self.tensors(2),3,None)]
        for qq, kk, vv, pos, scale in cases:
            with self.assertRaises(ValueError):
                cache.append_and_attend(0, qq, kk, vv, query_start=pos, scale=scale)
            self.assertEqual(cache.length(0),3)
            for x,y in zip(saved,cache.snapshot(0)):
                torch.testing.assert_close(x,y,rtol=0,atol=0)
        cache.append_and_attend(0,q,k,v,query_start=3,scale=0.25)
        self.assertEqual(cache.length(0),4)
        with self.assertRaises(ValueError):
            cache.append_and_attend(0,q,k,v,query_start=4)

    def test_computation_failure_is_atomic_and_retryable(self):
        cache = self.cache()
        cache.append_and_attend(0, *self.tensors(3), query_start=0)
        saved = cache.snapshot(0)
        q, k, v = self.tensors(1)
        with patch('kv_cache.attention', side_effect=RuntimeError('injected computation failure')):
            with self.assertRaisesRegex(RuntimeError, 'injected computation failure'):
                cache.append_and_attend(0, q, k, v, query_start=3)
        self.assertEqual(cache.length(0), 3)
        for actual, expected in zip(cache.snapshot(0), saved):
            torch.testing.assert_close(actual, expected, rtol=0, atol=0)
        expected = attention(q, torch.cat((saved[0], k), 2),
                             torch.cat((saved[1], v), 2), query_start=3)
        actual = cache.append_and_attend(0, q, k, v, query_start=3)
        torch.testing.assert_close(actual, expected, rtol=0, atol=0)
        self.assertEqual(cache.length(0), 4)

    def test_low_precision_configured_dtype(self):
        for dtype in (torch.float16, torch.bfloat16):
            with self.subTest(dtype=dtype):
                cache = self.cache(dtype=dtype)
                q, k, v = (x.to(dtype) for x in self.tensors(5))
                prefill = cache.append_and_attend(0, q[:, :, :4], k[:, :, :4],
                                                 v[:, :, :4], query_start=0)
                decoded = cache.append_and_attend(0, q[:, :, 4:], k[:, :, 4:],
                                                 v[:, :, 4:], query_start=4)
                actual = torch.cat((prefill, decoded), 2)
                self.assertEqual(actual.dtype, torch.float32)
                torch.testing.assert_close(actual, attention(q, k, v), atol=2e-6, rtol=2e-5)
                for stored in cache.snapshot(0):
                    self.assertEqual(stored.dtype, dtype)

    def test_invalid_configuration(self):
        for kwargs in ({'capacity':0},{'layers':True},{'q_heads':3},{'dtype':torch.int32}):
            with self.assertRaises(ValueError): self.cache(**kwargs)
        for layer in (-1, 2, True):
            with self.assertRaises(ValueError): self.cache().length(layer)


if __name__ == '__main__':
    unittest.main()
