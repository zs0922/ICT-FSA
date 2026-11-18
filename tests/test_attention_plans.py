"""Plan lifecycle tests. Fake transport checks binding, never claims FPGA numerics."""
import importlib
from dataclasses import replace
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "generators/fsa/python"), str(ROOT / "generators/easyfloat")]
from fsa.attention_backend import FsaBackend

CFG = dict(sa_rows=16, sa_cols=16, inst_queue_size=256, e_type="fp16", a_type="fp32",
           mem_base=0, mem_size=268435456, mem_align=8, spad_base=0, spad_size=3072,
           acc_base=0, acc_size=1088)


class FakeTransport:
    closed = False
    failed = False
    def __init__(self): self.captures = []
    def execute(self, kernel):
        self.captures.append(dict(inputs=[(t.data_ptr, bytes(t.data) if t.data is not None else None) for t in kernel.input],
                                  words=tuple(kernel.encoded_words)))
        kernel.output.data = bytes(kernel.output.size)
        return kernel.output, dict(timings={})
    def close(self): self.closed = True


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = Path(self.tmp.name) / "config.json"
        self.config.write_text(json.dumps(CFG))
        self.transport = FakeTransport()
        self.patches = [patch("fsa.attention_backend.verify_export", return_value=self.config),
                        patch("fsa.attention_backend.PersistentFPGA", return_value=self.transport)]
        for p in self.patches: p.start()
    def tearDown(self):
        for p in reversed(self.patches): p.stop()
        self.tmp.cleanup()
    def backend(self, **kw):
        return FsaBackend(export="fake", device="fake", bdf="fake", loaded_confirmation="unit-test fake", **kw)
    def arrays(self, nq=16, nk=16, value=.125):
        return [np.full((n, 16), value + i / 16, np.float16) for i, n in enumerate((nq, nk, nk))]
    def test_same_plan_binds_fresh_data(self):
        b = self.backend()
        a = self.arrays()
        b.attention(*a)
        first = self.transport.captures[-1]
        a[0][:] = .75
        a[1][:] = -.25
        a[2][:] = .5
        b.attention(*a)
        second = self.transport.captures[-1]
        self.assertEqual(first["words"], second["words"])
        self.assertEqual([x[0] for x in first["inputs"]], [x[0] for x in second["inputs"]])
        self.assertNotEqual(first["inputs"][0][1], second["inputs"][0][1])
        for captured, expected in zip(second["inputs"][:3], (a[0], a[1], a[2].T)):
            self.assertEqual(captured[1], expected.tobytes())
        self.assertEqual(b.cache_info()["compiles"], 1)
        self.assertEqual(b.cache_info()["hits"], 1)
    def test_alternating_shapes_and_eviction(self):
        b = self.backend(cache_capacity=2)
        for nq, nk in ((16, 16), (16, 32), (16, 16), (32, 16), (16, 32)):
            b.attention(*self.arrays(nq, nk))
        info = b.cache_info()
        self.assertEqual(info["hits"], 1)
        self.assertEqual(info["compiles"], 4)
        self.assertEqual(info["evictions"], 2)
        self.assertEqual(info["size"], 2)
        self.assertEqual(self.transport.captures[0]["words"], self.transport.captures[2]["words"])
        self.assertEqual(self.transport.captures[1]["words"], self.transport.captures[4]["words"])
    def test_no_cache_recompiles(self):
        b = self.backend(cache_capacity=0)
        for _ in range(2): b.attention(*self.arrays())
        self.assertEqual(b.cache_info()["compiles"], 2)
        self.assertEqual(b.cache_info()["size"], 0)
        self.assertEqual(self.transport.captures[0], self.transport.captures[1])
    def test_prepare_has_no_hardware_calls(self):
        b = self.backend()
        plan = b.prepare(16, 32)
        self.assertEqual(self.transport.captures, [])
        self.assertEqual(b.fpga_calls, 0)
        result = b.execute(plan, *self.arrays(16, 32))
        self.assertEqual(result.shape, (16, 16))
        self.assertEqual(b.fpga_calls, 1)
    def test_evicted_explicit_plan_remains_bound_and_usable(self):
        b = self.backend(cache_capacity=1)
        old = b.prepare(16, 16)
        b.prepare(32, 16)
        self.assertEqual(b.cache_info()["evictions"], 1)
        b.execute(old, *self.arrays(value=.25))
        self.assertEqual(self.transport.captures[-1]["words"], old.words)
        self.assertEqual(b.cache_info()["size"], 1)
    def test_byte_budget_prevents_oversized_retention(self):
        b = self.backend(cache_max_bytes=1)
        b.attention(*self.arrays())
        b.attention(*self.arrays(value=.5))
        self.assertEqual(b.cache_info()["compiles"], 2)
        self.assertEqual(b.cache_info()["size"], 0)
        self.assertEqual(b.cache_info()["bytes"], 0)
    def test_forged_words_and_layout_rejected_before_dma(self):
        b = self.backend()
        plan = b.prepare(16, 16)
        forged = [replace(plan, words=(0,) + plan.words[1:]),
                  replace(plan, output=replace(plan.output, address=4096)),
                  replace(plan, inputs=(replace(plan.inputs[0], address=4096),) + plan.inputs[1:])]
        for bad in forged:
            with self.assertRaises(ValueError): b.execute(bad, *self.arrays())
        self.assertEqual(self.transport.captures, [])
        b.execute(plan, *self.arrays())
        self.assertEqual(b.fpga_calls, 1)
    def test_close_with_deleted_config_releases_transport(self):
        b = self.backend()
        b.prepare(16, 16)
        self.config.unlink()
        b.close()
        self.assertTrue(self.transport.closed)
    def test_close_with_malformed_config_releases_transport(self):
        b = self.backend()
        b.prepare(16, 16)
        self.config.write_text("not JSON")
        b.close()
        self.assertTrue(self.transport.closed)
    def test_explicit_plan_reuse_is_not_cache_lookup_hit(self):
        b = self.backend()
        plan = b.prepare(16, 16)
        hits_before = b.cache_info()["hits"]
        b.execute(plan, *self.arrays())
        self.assertFalse(b.records[-1]["cache_hit"])
        self.assertTrue(b.records[-1]["plan_reused"])
        self.assertEqual(b.cache_info()["hits"], hits_before)
        b.attention(*self.arrays(value=.5))
        self.assertTrue(b.records[-1]["cache_hit"])
        self.assertTrue(b.records[-1]["plan_reused"])
        self.assertEqual(b.cache_info()["hits"], hits_before + 1)
    def test_wrong_shape_plan_rejected_before_dma(self):
        b = self.backend()
        plan = b.prepare(16, 32)
        with self.assertRaises(ValueError): b.execute(plan, *self.arrays(16, 16))
        self.assertEqual(self.transport.captures, [])
    def test_changed_config_rejected_before_dma(self):
        b = self.backend()
        plan = b.prepare(16, 16)
        changed = dict(CFG, mem_base=4096)
        self.config.write_text(json.dumps(changed))
        with self.assertRaises(ValueError): b.execute(plan, *self.arrays())
        self.assertEqual(self.transport.captures, [])
    def test_wrong_encoder_plan_rejected(self):
        legacy = self.backend(encoder="legacy")
        plan = legacy.prepare(16, 16)
        fast = self.backend(encoder="fast")
        with self.assertRaises(ValueError): fast.execute(plan, *self.arrays())
        self.assertEqual(self.transport.captures, [])
    def test_invalid_requests_leave_cache_empty(self):
        b = self.backend()
        for kw in ({"causal": True}, {"scale": 1.0}, {"mask": np.ones((16, 16))}):
            with self.assertRaises(ValueError): b.prepare(16, 16, **kw)
        self.assertEqual(b.cache_info()["compiles"], 0)
        self.assertEqual(self.transport.captures, [])
    def test_allocator_scope_restored(self):
        cfgmod = importlib.import_module("fsa.config")
        before = cfgmod.__dict__["__global_vars"]
        b = self.backend()
        for shape in ((16, 32), (32, 16), (16, 32)):
            b.attention(*self.arrays(*shape))
            self.assertIs(cfgmod.__dict__["__global_vars"], before)


if __name__ == "__main__": unittest.main()
