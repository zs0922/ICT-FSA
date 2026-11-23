"""CPU transport-layout tests, not FPGA/model execution."""
import struct
import unittest
import torch
from value_layout import pack_values


class LayoutTests(unittest.TestCase):
    def test_identity_and_padding(self):
        for dim in (16, 64, 128):
            for length in (0, 1, 15, 16, 17, 31, 1024):
                value = torch.arange(length * dim, dtype=torch.float32).reshape(length, dim)
                packed = pack_values(value)
                self.assertEqual(len(packed.payload), packed.tiles * dim * 64)
                for t in range(packed.tiles):
                    data = packed.tile(t)
                    for f in range(dim):
                        for k in range(16):
                            got = struct.unpack_from('<f', data, f * 64 + k * 4)[0]
                            want = (t * 16 + k) * dim + f if t * 16 + k < length else 0
                            self.assertEqual(got, want)
                with self.assertRaises(ValueError):
                    packed.tile(packed.tiles)

    def test_noncontiguous_and_signed_zero(self):
        value = torch.arange(16 * 17, dtype=torch.float32).reshape(16, 17).T
        self.assertFalse(value.is_contiguous())
        value[0, 0] = -0.0
        packed = pack_values(value)
        self.assertEqual(packed.payload[:4], struct.pack('<f', -0.0))
        self.assertEqual(struct.unpack_from('<f', packed.payload, 64 + 4)[0], value[1, 1])

    def test_rejections(self):
        bad = [torch.zeros(16, 32), torch.zeros(16, 16, dtype=torch.float16),
               torch.zeros(1, 16, 16), torch.full((16, 16), float('nan')),
               torch.full((16, 16), float('inf')),
               torch.full((16, 16), torch.finfo(torch.float32).tiny / 2)]
        for value in bad:
            with self.assertRaises(ValueError):
                pack_values(value)
        with self.assertRaises(TypeError):
            pack_values([[0.] * 16])


if __name__ == '__main__':
    unittest.main()
