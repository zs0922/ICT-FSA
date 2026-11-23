import struct
import unittest
import torch
from qk_layout import pack_qk


class QKLayoutTests(unittest.TestCase):
    def test_every_row_and_slice(self):
        for dim in (16, 64, 128):
            for nq, nk in ((0, 0), (1, 16), (16, 1), (7, 13), (16, 16)):
                q = torch.arange(nq * dim, dtype=torch.int32).reshape(nq, dim).to(torch.float16)
                k = (-torch.arange(nk * dim, dtype=torch.int32)).reshape(nk, dim).to(torch.float16)
                data = pack_qk(q, k)
                self.assertEqual((data.query_length, data.key_length, data.head_dim), (nq, nk, dim))
                self.assertEqual(len(data.payload), data.rows * 32)
                for s in range(data.slices):
                    for r in range(32):
                        for f in range(16):
                            row = 15 - r if r < 16 else r - 16
                            value = q[row, s * 16 + f].item() if r < 16 and row < nq else (
                                k[row, s * 16 + f].item() if r >= 16 and row < nk else 0.)
                            offset = ((s * 32 + r) * 16 + f) * 2
                            self.assertEqual(data.payload[offset:offset + 2], struct.pack('<e', value))

    def test_noncontiguous_and_signed_zero(self):
        q = torch.zeros((16, 32), dtype=torch.float16)[:, ::2]
        q[0, 0] = -0.0
        k = q.clone()
        self.assertFalse(q.is_contiguous())
        data = pack_qk(q, k)
        self.assertEqual(data.payload[15 * 32:15 * 32 + 2], b'\x00\x80')
        self.assertEqual(data.payload[16 * 32:16 * 32 + 2], b'\x00\x80')

    def test_invalid_inputs(self):
        good = torch.zeros((16, 16), dtype=torch.float16)
        bad = [good.float(), torch.zeros((17, 16), dtype=torch.float16),
               torch.zeros((16, 32), dtype=torch.float16), good.unsqueeze(0),
               torch.full_like(good, float('inf')), torch.full_like(good, float('nan')),
               torch.full_like(good, torch.finfo(torch.float16).tiny / 2)]
        for value in bad:
            for q, k in ((value, good), (good, value)):
                with self.assertRaises(ValueError):
                    pack_qk(q, k)
        with self.assertRaises(ValueError):
            pack_qk(good, torch.zeros((16, 64), dtype=torch.float16))
        with self.assertRaises(TypeError):
            pack_qk([], good)


if __name__ == '__main__':
    unittest.main()
