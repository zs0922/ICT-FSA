import struct
import unittest
import torch
from output_layout import unpack_output


class OutputLayoutTests(unittest.TestCase):
    def test_feature_query_order(self):
        for dim in (16, 64, 128):
            words = [float(q * 1000 + f) for f in range(dim) for q in range(16)]
            words[0] = -0.0
            payload = struct.pack('<' + 'f' * len(words), *words)
            result = unpack_output(payload, dim, completed=True)
            self.assertEqual(tuple(result.shape), (16, dim))
            self.assertEqual(result.dtype, torch.float32)
            self.assertTrue(result.is_contiguous())
            self.assertTrue(torch.signbit(result[0, 0]))
            for q in range(16):
                for f in range(dim):
                    self.assertEqual(result[q, f].item(), q * 1000 + f)
            result[0, 0] = 42
            self.assertEqual(payload[:4], struct.pack('<f', -0.0))

    def test_reject_uncommitted_or_malformed(self):
        payload = bytes(1024)
        for done in (False, None, 1, 'done'):
            with self.assertRaises(ValueError):
                unpack_output(payload, 16, completed=done)
        for dim in (0, 32, 16.0, True):
            with self.assertRaises(ValueError):
                unpack_output(payload, dim, completed=True)
        for data in (payload[:-1], payload + b'\0'):
            with self.assertRaises(ValueError):
                unpack_output(data, 16, completed=True)
        with self.assertRaises(TypeError):
            unpack_output(bytearray(payload), 16, completed=True)
        for value in (float('nan'), float('inf'), -float('inf')):
            with self.assertRaises(ValueError):
                unpack_output(struct.pack('<f', value) + payload[4:], 16, completed=True)


if __name__ == '__main__':
    unittest.main()
