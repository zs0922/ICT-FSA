"""ABI regression: use legacy encoder as independent reference."""
import json
from pathlib import Path
import random
import sys
import tempfile
import types
import unittest

ROOT = Path(__file__).resolve().parents[1]
# Encoder-only tests do not require torch or numpy. Use a private package name.
PKG = "_fast_encode_test_fsa"
pkg = types.ModuleType(PKG)
pkg.__path__ = [str(ROOT / "generators/fsa/python/fsa")]
sys.modules[PKG] = pkg
I = __import__(PKG + ".instructions", fromlist=["*"])
encode = __import__(PKG + ".fast_encode", fromlist=["encode_instructions"]).encode_instructions


def examples():
    return [I.FenceInstruction(True, False, True),
            I.MatrixInstruction(I.MatrixInstructionHeader(0, True, 1, True, 2, 4, False),
                                I.MatrixInstructionSpad(0, 1, False, True, False),
                                I.MatrixInstrucionAcc(1, -1, True)),
            I.DMAInstruction(I.DMAInstructionHeader(1, True, 2, False, 3, 1, 256),
                             I.DMAInstrucionSRAM(3, 1, False, 4),
                             I.DMAInstrucionMem(1 << 34, 32, 64))]


class EncoderTests(unittest.TestCase):
    def assert_equivalent(self, insts):
        self.assertEqual(encode(iter(insts)), tuple(w for i in insts for w in i.to_ui32_list()))

    def test_empty_and_mixed(self):
        self.assertEqual(encode([]), ())
        self.assert_equivalent(examples() * 3)

    def test_all_field_boundaries_and_invalid_ranges(self):
        module = sys.modules[PKG + ".fast_encode"]
        f, m, d = examples()
        for obj, fields, inst in ((f,module._FENCE,f), (m.header,module._MX_HEADER,m),
              (m.spad,module._SPAD,m),(m.acc,module._ACC,m),
              (d.header,module._DMA_HEADER,d),(d.sram,module._SRAM,d),(d.mem,module._MEM,d)):
            for name, shift, low, high, mask in fields:
                old = getattr(obj, name)
                for value in (low, high-1):
                    setattr(obj, name, value)
                    self.assert_equivalent([inst])
                for value in (low-1, high):
                    setattr(obj, name, value)
                    with self.assertRaises(AssertionError): inst.to_ui32_list()
                    with self.assertRaises(AssertionError): encode([inst])
                if low < 0:
                    setattr(obj,name,True)
                    with self.assertRaises(AssertionError): inst.to_ui32_list()
                    with self.assertRaises(AssertionError): encode([inst])
                setattr(obj, name, old)

    def test_random_streams(self):
        rng = random.Random(20261118)
        module = sys.modules[PKG + ".fast_encode"]
        stream=[]
        for _ in range(200):
            f,m,d=examples()
            for obj, fields in ((f,module._FENCE),(m.header,module._MX_HEADER),
                (m.spad,module._SPAD),(m.acc,module._ACC),(d.header,module._DMA_HEADER),
                (d.sram,module._SRAM),(d.mem,module._MEM)):
                for name, shift, low, high, mask in fields:
                    setattr(obj,name,rng.randrange(low,high))
            stream.extend((f,m,d))
        self.assert_equivalent(stream)

    def test_subclasses_keep_overridden_encoding(self):
        class Fence(I.FenceInstruction):
            @property
            def bits(self): return 0x1234
        class Spad(I.MatrixInstructionSpad):
            @property
            def bits(self): return 0x4567
        m=examples()[1]
        m.spad=Spad(0,0,False,False,False)
        self.assert_equivalent([Fence(False,False,False),m])

    def test_attention_shape_streams(self):
        # Full integration check when the project's numerical environment is installed.
        sys.path[:0]=[str(ROOT/"generators/fsa/python"),str(ROOT/"generators/easyfloat")]
        try:
            import numpy as np
            import fsa as F
            from fsa.config import runtime_scope
            from fsa.fast_encode import encode_instructions
            from main import scaled_dot_product_attention
        except ModuleNotFoundError as exc:
            self.skipTest(f"Numerical environment unavailable: {exc}")
        cfg=dict(sa_rows=16,sa_cols=16,inst_queue_size=256,e_type="fp16",a_type="fp32",
                 mem_base=0,mem_size=268435456,mem_align=8,spad_base=0,spad_size=3072,
                 acc_base=0,acc_size=1088)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"config.json"
            path.write_text(json.dumps(cfg))
            for nq,nk in ((16,16),(16,32),(32,16),(64,128),(256,256),(1024,1024)):
                with runtime_scope(path):
                    q=np.zeros((nq,16),np.float16); k=np.zeros((nk,16),np.float16)
                    kernel=scaled_dot_product_attention(F.from_numpy(q),F.from_numpy(k),F.from_numpy(k.T),16,16)
                    self.assertEqual(encode_instructions(kernel.instructions),
                        tuple(w for inst in kernel.instructions for w in inst.to_ui32_list()))


if __name__ == "__main__": unittest.main()
