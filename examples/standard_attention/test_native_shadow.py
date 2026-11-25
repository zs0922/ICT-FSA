"""Native mapped-memory smoke and protocol failure containment; no FPGA access."""
import ctypes,json,struct,subprocess,sys,tempfile,unittest
from pathlib import Path
from native_shadow import load
from test_mmio import Transport,fixture
from mmio import COMMAND,START,SHADOW

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();out=Path(cls.tmp.name)/'build'
        subprocess.run([sys.executable,str(Path(__file__).with_name('build_native_shadow.py')),'--out',str(out)],check=True,capture_output=True)
        cls.helper=load(json.loads((out/'build.json').read_text())['binary'])
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_exact_26_stores_and_bounds(self):
        data=(ctypes.c_uint32*28)(*([0xdeadbeef]*28));words=list(range(26))
        self.helper.write_shadow(ctypes.addressof(data)+4,struct.pack('<26I',*words))
        self.assertEqual(list(data),[0xdeadbeef]+words+[0xdeadbeef])
        for ptr,payload in ((0,bytes(104)),(ctypes.addressof(data)+1,bytes(104)),(ctypes.addressof(data),bytes(100))):
            with self.assertRaises(ValueError):self.helper.write_shadow(ptr,payload)
    def test_batch_preserves_start_and_checks(self):
        t=Transport();seen=[]
        def batch(address,payload):
            self.assertFalse(any(v==START and a==COMMAND for a,v in t.writes))
            for i,v in enumerate(struct.unpack('<26I',payload)):
                t.write32(address+4*i,v);self.assertEqual(t.read32(address+4*i),v)
            seen.append(address)
        t.write_shadow_checked=batch;c=t.client();c.submit(fixture())
        self.assertEqual(seen,[0x1000+SHADOW]);self.assertEqual(len(t.writes),27)
        t.complete();c.wait(timeout_seconds=1);self.assertIsNone(c.inflight)
    def test_partial_batch_failure_never_starts_or_reuses(self):
        for error in (RuntimeError,KeyboardInterrupt,SystemExit):
            with self.subTest(error=error):
                t=Transport()
                def batch(address,payload):
                    t.write32(address,128);raise error('partial shadow')
                t.write_shadow_checked=batch;c=t.client()
                with self.assertRaises(error):c.submit(fixture())
                self.assertTrue(c.poisoned);self.assertIsNone(c.inflight)
                self.assertNotIn((COMMAND,START),t.writes)
                before=list(t.writes)
                with self.assertRaises(RuntimeError):c.submit(fixture())
                self.assertEqual(t.writes,before)
if __name__=='__main__':unittest.main()
