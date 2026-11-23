from dataclasses import replace
import unittest
from descriptor import TileDescriptor


def base():
    return TileDescriptor(job_id=1, context_id=7, q_identity=11, head_dim=16,
        value_dim=16, query_base=0, query_end=16, key_base=0, kv_length=16,
        fresh=True, last_tile=True, causal=True, qk_address=0x1000,
        value_address=0x4000, output_address=0x8000,
        memory_base=0x1000, memory_limit=0x10000)


class DescriptorTests(unittest.TestCase):
    def test_valid_boundaries(self):
        for hd in (16, 64, 128):
            for vd in (16, 64, 128):
                d = replace(base(), head_dim=hd, value_dim=vd)
                self.assertIs(d.validate(), d)
        replace(base(), memory_limit=0x8400).validate()  # exact exclusive end
        replace(base(), query_end=0, kv_length=0).validate()
        replace(base(), kv_length=32, last_tile=False, output_address=1).validate()

    def test_context(self):
        first = replace(base(), kv_length=32, last_tile=False).validate()
        second = replace(first, job_id=2, fresh=False, key_base=16, last_tile=True)
        second.validate(first)
        for changes in ({'context_id': 8}, {'q_identity': 12}, {'query_end': 15},
                        {'head_dim': 64}, {'value_dim': 64}, {'causal': False},
                        {'key_base': 0, 'last_tile': False}):
            with self.assertRaises(ValueError):
                replace(second, **changes).validate(first)
        with self.assertRaises(ValueError):
            second.validate()
        with self.assertRaises(ValueError):
            second.validate(second)
        base().validate(second)  # fresh replaces the closed context

    def test_invalid_descriptors(self):
        for changes in ({'job_id': -1}, {'context_id': 2**32}, {'q_identity': 2**64},
                        {'head_dim': 32}, {'value_dim': True}, {'fresh': 1},
                        {'query_base': 17}, {'query_base': 0xfffffff1, 'query_end': 0xffffffff},
                        {'key_base': 16}, {'last_tile': False},
                        {'memory_base': 0x10000}, {'memory_limit': 0x83ff},
                        {'qk_address': 0x1001}, {'value_address': 0},
                        {'qk_address': 2**64-32}, {'output_address': 2**64-32},
                        {'output_address': 0x1000}, {'output_address': 0x4000}):
            with self.assertRaises(ValueError, msg=str(changes)):
                replace(base(), **changes).validate()


if __name__ == '__main__':
    unittest.main()
