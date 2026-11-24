"""Host fault containment with prepared GQA reuse; no FPGA reset/recovery claim."""
import unittest
import torch
from backend import AttentionBackend
from test_backend import EmulatedTransport
from mmio import COMMAND,START,ACK,STATUS,BUSY,ERROR,COMPLETED_JOB,SHADOW

class FaultTransport(EmulatedTransport):
    def __init__(self,kind):super().__init__();self.kind=kind;self.events=[]
    def read32(self,address):
        self.events.append(('read',address))
        return super().read32(address)
    def upload(self,address,data):
        self.events.append(('upload',address))
        if self.kind=='upload' and self.starts==2:raise OSError('third head DMA failure')
        return super().upload(address,data)
    def download(self,address,size):
        self.events.append(('download',address))
        if self.kind=='short-read' and self.starts==3:return b'bad'
        return super().download(address,size)
    def write32(self,address,value):
        self.events.append(('write',address,value))
        if self.kind=='shadow' and self.starts==2 and address==0x9000+SHADOW:
            raise OSError('third head shadow write failure')
        super().write32(address,value)
        if self.starts==3 and address==0x9000+COMMAND and value==START:
            if self.kind=='timeout':self.regs[STATUS]=BUSY
            if self.kind=='endpoint-error':self.regs[STATUS]=ERROR
            if self.kind=='wrong-id':self.regs[COMPLETED_JOB]^=1

class Tests(unittest.TestCase):
    def test_cached_head_fault_stops_remaining_heads_and_reuse(self):
        q=torch.ones(1,4,1,128,dtype=torch.float16)
        k=torch.ones(1,1,1,128,dtype=torch.float16);v=k.float()
        for kind in ('upload','shadow','timeout','endpoint-error','wrong-id','short-read'):
            with self.subTest(kind=kind):
                t=FaultTransport(kind);b=AttentionBackend(t,workspace_base=0,workspace_limit=24576)
                now=[0.]
                def tick():now[0]+=.001;return now[0]
                b.port.clock=tick;b.port.sleep=lambda _:None
                with self.assertRaises((OSError,RuntimeError,TimeoutError,ValueError)):
                    b.grouped_attention(q,k,v,timeout_seconds=.01)
                self.assertTrue(b.poisoned);self.assertFalse(b.lock.locked())
                self.assertEqual(t.starts,2 if kind in ('upload','shadow') else 3)
                acks=sum(e==('write',0x9000+COMMAND,ACK) for e in t.events)
                self.assertEqual(acks,3 if kind=='short-read' else 2)
                if kind in ('timeout','endpoint-error','wrong-id'):
                    self.assertEqual(b.port.inflight.job_id,3)
                before=list(t.events)
                with self.assertRaisesRegex(RuntimeError,'poisoned'):b.grouped_attention(q,k,v)
                with self.assertRaisesRegex(RuntimeError,'poisoned'):b.attention(q[0,0],k[0,0],v[0,0])
                self.assertEqual(t.events,before) # no ACK/reset/new upload after failure
if __name__=='__main__':torch.set_num_threads(1);unittest.main()
