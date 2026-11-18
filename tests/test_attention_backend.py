import importlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"generators/fsa/python"),str(ROOT/"generators/easyfloat")]
import fsa as F
from fsa.config import runtime_scope
from fsa.attention_backend import validate,ReferenceBackend,FsaBackend,PersistentFPGA,verify_export
from main import scaled_dot_product_attention

CFG=dict(sa_rows=16,sa_cols=16,inst_queue_size=256,e_type="fp16",a_type="fp32",
         mem_base=0,mem_size=268435456,mem_align=8,spad_base=0,spad_size=3072,acc_base=0,acc_size=1088)

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.config=Path(self.tmp.name)/"config.json"
        self.config.write_text(json.dumps(CFG))
        self.x=np.ones((16,16),dtype=np.float16)*0.125
    def tearDown(self):self.tmp.cleanup()
    def test_validation(self):
        validate(self.x,self.x,self.x)
        for kw in (dict(causal=True),dict(mask=np.ones((16,16))),dict(scale=1.0)):
            with self.assertRaises(ValueError):validate(self.x,self.x,self.x,**kw)
        for x in (np.ones((15,16),dtype=np.float16),np.ones((16,32),dtype=np.float16),
                  self.x[:,::-1],self.x*float("inf")):
            with self.assertRaises(ValueError):validate(x,self.x,self.x)
        with self.assertRaises(TypeError):validate(self.x.astype(np.float32),self.x,self.x)
        with self.assertRaises(ValueError):validate(self.x,self.x,np.zeros((32,16),np.float16))
    def test_scope_and_alternating_lengths(self):
        cfgmod=importlib.import_module("fsa.config")
        before=cfgmod.__dict__["__global_vars"]
        addresses=[]
        for sq,sk in ((16,16),(32,16),(16,32),(256,256),(16,16)):
            with runtime_scope(self.config):
                q=np.zeros((sq,16),np.float16);k=np.zeros((sk,16),np.float16)
                kernel=scaled_dot_product_attention(F.from_numpy(q),F.from_numpy(k),F.from_numpy(k.T),16,16)
                self.assertEqual(len(kernel.input),4)
                addresses.append(kernel.input[0].data_ptr)
                self.assertEqual(kernel.output.shape,(16,sq))
            self.assertIs(cfgmod.__dict__["__global_vars"],before)
        self.assertEqual(addresses,[0]*5)
    def test_exception_cleanup(self):
        @F.kernel
        def bad():raise ValueError("failure")
        with runtime_scope(self.config):
            with self.assertRaises(ValueError):bad()
            kernel=scaled_dot_product_attention(F.from_numpy(self.x),F.from_numpy(self.x),F.from_numpy(self.x.T),16,16)
            self.assertTrue(kernel.instructions)
            with self.assertRaises(RuntimeError):
                with runtime_scope(self.config):pass
    def test_reference_uniform_attention(self):
        q=np.zeros((16,16),np.float16)
        v=np.arange(256,dtype=np.float16).reshape(16,16)/256
        for kind in ("torch","easyfloat"):
            backend=ReferenceBackend(kind)
            out=backend.attention(q,q,np.ascontiguousarray(v))
            np.testing.assert_allclose(out,np.broadcast_to(v.astype(np.float32).mean(0),out.shape),atol=1e-6)
            self.assertEqual(backend.fpga_calls,0)
    def test_reject_export_before_open(self):
        with self.assertRaises(ValueError):
            FsaBackend(export="missing",device="xdma0",bdf="0000:18:00.0",loaded_confirmation="")
        with patch("fsa.attention_backend.PersistentFPGA") as transport:
            with self.assertRaises(FileNotFoundError):
                FsaBackend(export="missing",device="xdma0",bdf="0000:18:00.0",loaded_confirmation="test")
            transport.assert_not_called()
    def test_backend_reuse_with_fake_transport(self):
        class Fake:
            closed=False;failed=False
            def execute(self,k):
                # Plumbing only; not numerical hardware simulation.
                k.output.data=np.zeros(k.output.size,dtype=np.uint8).tobytes()
                return k.output,{}
            def close(self):self.closed=True
        with patch("fsa.attention_backend.verify_export",return_value=self.config),patch("fsa.attention_backend.PersistentFPGA",return_value=Fake()) as factory:
            b=FsaBackend(export="fake",device="fake",bdf="fake",loaded_confirmation="test-only")
            for _ in range(10):
                out=b.attention(self.x,self.x,self.x)
                self.assertEqual(out.shape,(16,16))
                self.assertEqual(out.dtype,np.float32)
            self.assertEqual(b.fpga_calls,10);factory.assert_called_once()
            b.close()
            with self.assertRaises(RuntimeError):b.attention(self.x,self.x,self.x)
    def test_poisoned_transport(self):
        e=PersistentFPGA.__new__(PersistentFPGA)
        e.closed=False;e.failed=True
        with self.assertRaises(RuntimeError):e.execute(None)

if __name__=="__main__":unittest.main()
