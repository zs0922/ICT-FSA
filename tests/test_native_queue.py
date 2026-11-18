import ctypes
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'generators/fsa/python'))
from fsa.native_queue import NativeQueue

class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.lib=Path(cls.tmp.name)/'queue.so'
        subprocess.run(['cc','-O2','-std=c11','-shared','-fPIC',str(ROOT/'generators/fsa/python/native/queue_store.c'),'-o',str(cls.lib)],check=True)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_same_destination_and_slice(self):
        memory=(ctypes.c_uint32*4)(11,22,33,44)
        class MMIO:
            page_size=4096
            def _map_page(self,addr):return ctypes.addressof(memory),addr
        q=NativeQueue(self.lib)
        q.write(MMIO(),4,b'\x01\0\0\0\xff\xff\xff\xff\x03\0\0\0',1,1)
        self.assertEqual(list(memory),[11,0xffffffff,33,44])
        q.write(MMIO(),4,b'\x01\0\0\0\x02\0\0\0\x03\0\0\0',0,3)
        self.assertEqual(list(memory),[11,3,33,44])
    def test_invalid_ranges_before_mapping(self):
        q=NativeQueue(self.lib)
        for addr,packed,start,count in [(1,b'1234',0,1),(0,b'123',0,1),(0,b'1234',1,1),(0,b'1234',-1,1)]:
            with self.assertRaises(ValueError):q.write(None,addr,packed,start,count)
        q.write(None,0,b'',0,0)

if __name__=='__main__':unittest.main()
