import struct
import unittest
from dataclasses import replace
from descriptor import TileDescriptor
from mmio import *


def fixture():
    return TileDescriptor(job_id=0x11223344, context_id=0x55667788,
        q_identity=0x123456789abcdef0, head_dim=128, value_dim=64,
        query_base=0, query_end=16, key_base=0, kv_length=16,
        fresh=True, last_tile=True, causal=True,
        qk_address=0x100001000, value_address=0x100010000,
        output_address=0x100020000, memory_base=0x100000000,
        memory_limit=0x100100000)


class Transport:
    def __init__(self):
        self.regs={CAP:CAPABILITY,ABI:VERSION,STATUS:0,ERROR_CODE:0}
        self.writes=[]
        self.now=0
        self.fail_at=None
    def read32(self, address):
        return self.regs.get(address-0x1000,0)
    def write32(self, address, value):
        offset=address-0x1000
        if self.fail_at==offset:raise OSError('injected transport response error')
        self.writes.append((offset,value))
        self.regs[offset]=value
        if offset==COMMAND:
            if value==START:
                self.regs[SUBMITTED_JOB]=self.regs[SHADOW+19*4]
                self.regs[STATUS]=BUSY|PENDING
            elif value==ACK:
                self.regs[STATUS]=0
    def complete(self):
        self.regs[STATUS]=DONE
        self.regs[COMPLETED_JOB]=self.regs[SUBMITTED_JOB]
    def clock(self):return self.now
    def sleep(self,seconds):self.now+=seconds
    def client(self):return DescriptorPort(self,base=0x1000,clock=self.clock,sleep=self.sleep)


class Tests(unittest.TestCase):
    def test_words_and_dimensions(self):
        words=struct.unpack('<26I',pack_descriptor(fixture()))
        self.assertEqual(words,(128,64,7,0,16,0,16,0x1000,1,0x10000,1,
            0x20000,1,0,1,0x100000,1,0x9abcdef0,0x12345678,
            0x11223344,0x55667788,0,0,0,0,0))
        for head in (16,64,128):
            for value in (16,64,128):
                self.assertEqual(len(pack_descriptor(replace(fixture(),head_dim=head,value_dim=value))),104)
    def test_repeated_context_and_completion(self):
        t=Transport();c=t.client();d=replace(fixture(),last_tile=False,kv_length=32)
        c.submit(d);self.assertEqual(len(t.writes),27)
        self.assertEqual(t.writes[-1],(COMMAND,START))
        with self.assertRaises(RuntimeError):c.submit(d)
        t.complete();r=c.wait(timeout_seconds=1)
        self.assertEqual(r['job_id'],d.job_id);self.assertEqual(c.previous,d)
        next_d=replace(d,fresh=False,last_tile=True,key_base=16,job_id=42)
        c.submit(next_d);t.complete();c.wait(timeout_seconds=1)
        self.assertEqual(c.previous,next_d);self.assertFalse(c.poisoned)
    def test_no_io_on_bad_descriptor_or_capability(self):
        t=Transport();c=t.client()
        with self.assertRaises(ValueError):c.submit(replace(fixture(),head_dim=32))
        self.assertFalse(t.writes)
        t.regs[CAP]=0
        with self.assertRaises(RuntimeError):t.client()
        self.assertFalse(t.writes)
        t.regs[CAP]=CAPABILITY;t.regs[STATUS]=DONE
        with self.assertRaises(RuntimeError):t.client()
        self.assertFalse(t.writes)
    def test_error_priority_and_mismatch(self):
        for status,wrong_id in ((DONE|ERROR,False),(DONE,True),(DONE|BUSY,False)):
            t=Transport();c=t.client();d=fixture();c.submit(d);t.complete()
            t.regs[STATUS]=status
            if wrong_id:t.regs[COMPLETED_JOB]^=1
            with self.assertRaises(RuntimeError):c.wait(timeout_seconds=1)
            self.assertTrue(c.poisoned);self.assertIsNone(c.previous)
            self.assertNotIn((COMMAND,ACK),t.writes)
    def test_timeout_retains_task_and_never_retries(self):
        t=Transport();c=t.client();d=fixture();c.submit(d)
        with self.assertRaises(TimeoutError):c.wait(timeout_seconds=.01,poll_seconds=.003)
        self.assertEqual(c.inflight,d);self.assertTrue(c.poisoned)
        count=len(t.writes)
        with self.assertRaises(RuntimeError):c.submit(d)
        self.assertEqual(len(t.writes),count)
        self.assertNotIn((COMMAND,ACK),t.writes)
    def test_transport_failure_and_poll_validation(self):
        t=Transport();c=t.client();t.fail_at=COMMAND
        with self.assertRaises(OSError):c.submit(fixture())
        self.assertTrue(c.poisoned);self.assertIsNotNone(c.inflight)
        t=Transport();c=t.client();c.submit(fixture())
        for timeout,poll in ((0,0),(float('nan'),0),(1,-1),(True,0),(1,float('inf'))):
            with self.assertRaises(ValueError):c.wait(timeout_seconds=timeout,poll_seconds=poll)
        self.assertFalse(c.poisoned)

if __name__=='__main__':unittest.main()
