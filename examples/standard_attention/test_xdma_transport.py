"""File-backed I/O fault tests only; no device nodes opened."""
import os
import tempfile
import unittest
from unittest.mock import patch
from unittest.mock import Mock
from xdma_transport import XDMATransport
from test_backend import EmulatedTransport
from backend import AttentionBackend
import torch

class Tests(unittest.TestCase):
    def transport(self):
        # Bypass hardware constructor for unit tests; separate regular files
        # prove offsets/short-transfer handling, not driver or board behavior.
        t=XDMATransport.__new__(XDMATransport)
        t.mmio=None;t.closed=False;t.poisoned=False;t.base=0;t.limit=24576
        fd,path=tempfile.mkstemp();os.unlink(path)
        t.read_fd=fd;t.write_fd=os.dup(fd)
        self.addCleanup(t.close)
        return t
    def test_offsets_reuse_and_close(self):
        t=self.transport();r,w=t.read_fd,t.write_fd
        t.upload(32,b'x'*64);t.upload(128,b'y'*32)
        self.assertEqual(t.download(32,64),b'x'*64)
        self.assertEqual(t.download(128,32),b'y'*32)
        self.assertEqual((r,w),(t.read_fd,t.write_fd))
        t.close();t.close()
        with self.assertRaises(RuntimeError):t.download(32,32)
    def test_metrics_writes_require_explicit_opt_in(self):
        t=self.transport();t.mmio=Mock()
        for address,value in ((0x902c,1),(0x9030,0)):
            with self.assertRaises(ValueError):t.write32(address,value)
        t.mmio.dev_mmio_write.assert_not_called()
        t.enable_metrics=True
        for address,value in ((0x902c,1),(0x902c,2),(0x9030,0),(0x9030,71)):
            t.write32(address,value)
        self.assertEqual(t.mmio.dev_mmio_write.call_count,4)
        for address,value in ((0x902c,0),(0x902c,3),(0x9030,72),(0x9030,-1),(0x9034,0)):
            with self.assertRaises(ValueError):t.write32(address,value)
        self.assertEqual(t.mmio.dev_mmio_write.call_count,4)
        self.assertFalse(t.poisoned)
    def test_short_read_poison(self):
        t=self.transport()
        with self.assertRaises(OSError):t.download(0,32)
        with self.assertRaises(RuntimeError):t.upload(0,b'x'*32)
    def test_short_write_no_retry(self):
        t=self.transport()
        with patch('xdma_transport.os.pwrite',return_value=16) as write:
            with self.assertRaises(OSError):t.upload(0,b'x'*32)
            self.assertEqual(write.call_count,1)
        self.assertTrue(t.poisoned)
    def test_span(self):
        t=self.transport()
        for addr,size in ((1,32),(-32,32),(24576,32),(0,31)):
            with self.assertRaises(ValueError):t.download(addr,size)
        self.assertFalse(t.poisoned)
    def test_mmap_shadow_failure_no_start(self):
        t=EmulatedTransport();t.observable_write_response=False
        original=t.write32
        def drop(address,value):
            if address!=0x9080:original(address,value)
        t.write32=drop
        b=AttentionBackend(t,workspace_base=0,workspace_limit=24576)
        q=torch.ones(16,16).half();v=q.float()
        with self.assertRaisesRegex(RuntimeError,'readback'):b.attention(q,q,v)
        self.assertEqual(t.starts,0);self.assertTrue(b.poisoned)
    def test_mmap_readback_success(self):
        t=EmulatedTransport();t.observable_write_response=False
        b=AttentionBackend(t,workspace_base=0,workspace_limit=24576)
        q=torch.ones(16,16).half()
        result,trace=b.attention(q,q,q.float())
        torch.testing.assert_close(result,q.float())
        self.assertEqual(trace['completed_tiles'],1)
    def test_rejected_start_detected(self):
        t=EmulatedTransport();t.observable_write_response=False
        original=t.write32
        def reject(address,value):
            if address==0x900c and value==1:
                t.regs[0x10]=1 # stale submitted ID must not establish acceptance
            else:original(address,value)
        t.write32=reject
        b=AttentionBackend(t,workspace_base=0,workspace_limit=24576)
        q=torch.ones(16,16).half()
        with self.assertRaisesRegex(RuntimeError,'observable endpoint'):b.attention(q,q,q.float())
        self.assertTrue(b.poisoned)

if __name__=='__main__':
    torch.set_num_threads(1)
    unittest.main()
