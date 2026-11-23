"""Software transport emulation tests; no RTL or FPGA execution claimed."""
import math
import struct
import unittest
import numpy as np
import torch
from backend import AttentionBackend
from mmio import *

class EmulatedTransport:
    execution_backend='software-protocol-emulation'
    def __init__(self):
        self.regs={CAP:CAPABILITY,ABI:VERSION,STATUS:0}
        self.memory={};self.uploads=0;self.fail_upload=False;self.starts=0
        self.keys=[];self.values=[]
    def read32(self,address):return self.regs.get(address-0x9000,0)
    def write32(self,address,value):
        off=address-0x9000;self.regs[off]=value
        if off!=COMMAND:return
        if value==ACK:self.regs[STATUS]=0;return
        assert value==START
        w=[self.regs[SHADOW+i*4] for i in range(26)]
        d,vd,flags,qb,qe,kb,n=w[:7]
        addr=lambda i:w[i]|w[i+1]<<32
        p=np.frombuffer(self.memory[addr(7)],dtype='<f2').reshape(d//16,32,16).astype('float32')
        q=torch.from_numpy(p[:,:16,:][:,::-1,:].copy().transpose(1,0,2).reshape(16,d))
        k=torch.from_numpy(p[:,16:,:].copy().transpose(1,0,2).reshape(16,d))
        v=torch.from_numpy(np.frombuffer(self.memory[addr(9)],dtype='<f4').reshape(vd,16).T.copy())
        if flags&1:self.keys=[];self.values=[]
        self.keys.append(k[:max(0,min(16,n-kb))]);self.values.append(v[:max(0,min(16,n-kb))])
        if flags&2:
            keys=torch.cat(self.keys);values=torch.cat(self.values)
            scores=q@keys.T/math.sqrt(d)
            visible=torch.ones_like(scores,dtype=torch.bool)
            if flags&4:visible &= torch.arange(n)[None,:] <= qb+torch.arange(16)[:,None]
            visible &= (qb+torch.arange(16))[:,None]<qe
            scores=scores.masked_fill(~visible,-torch.inf)
            probs=torch.softmax(scores,dim=-1).nan_to_num()
            out=probs@values
            self.memory[addr(11)]=out.T.contiguous().numpy().astype('<f4').tobytes()
        self.regs[SUBMITTED_JOB]=self.regs[COMPLETED_JOB]=w[19]
        self.regs[STATUS]=DONE;self.starts+=1
    def upload(self,address,data):
        self.uploads+=1
        if self.fail_upload:raise OSError('DMA failure')
        self.memory[address]=data
    def download(self,address,size):
        data=self.memory[address];assert len(data)==size;return data

class Tests(unittest.TestCase):
    def backend(self):
        t=EmulatedTransport();return t,AttentionBackend(t,workspace_base=0,workspace_limit=24576)
    def inputs(self,l,n,d):
        # Normal FP16 values without subnormals, reproducible and bounded.
        q=torch.randint(-8,9,(l,d)).half()/8
        k=torch.randint(-8,9,(n,d)).half()/8
        v=torch.randint(-8,9,(n,d)).float()/8
        return q,k,v
    def test_prefill_decode_tails_and_reuse(self):
        torch.manual_seed(7)
        t,b=self.backend();last=0
        for d in (16,64,128):
            for l,n,start in ((33,33,0),(1,65,64),(17,65,48),(3,0,0)):
                for causal in (True,False):
                    q,k,v=self.inputs(l,n,d)
                    actual,trace=b.attention(q,k,v,query_start=start,causal=causal)
                    mask=torch.ones(l,n,dtype=torch.bool)
                    if causal:mask &= torch.arange(n)[None,:]<=start+torch.arange(l)[:,None]
                    expected=torch.nn.functional.scaled_dot_product_attention(q.float(),k.float(),v,attn_mask=mask)
                    torch.testing.assert_close(actual,expected,atol=2e-6,rtol=2e-5)
                    count=((l+15)//16)*max(1,(n+15)//16)
                    self.assertEqual(trace['completed_tiles'],count)
                    self.assertEqual(t.starts-last,count);last=t.starts
                    self.assertEqual(trace['execution'],'software-protocol-emulation')
                    self.assertGreaterEqual(trace['timing']['total_seconds'],trace['timing']['prepare_seconds'])
    def test_invalid_late_tile_before_dma(self):
        t,b=self.backend();q,k,v=self.inputs(33,33,64);k[-1,0]=float('nan')
        with self.assertRaises(ValueError):b.attention(q,k,v)
        self.assertEqual(t.uploads,0);self.assertFalse(b.poisoned)
    def test_dma_failure_poison(self):
        t,b=self.backend();t.fail_upload=True
        q,k,v=self.inputs(16,16,16)
        with self.assertRaises(OSError):b.attention(q,k,v)
        t.fail_upload=False
        with self.assertRaises(RuntimeError):b.attention(q,k,v)
        self.assertEqual(t.uploads,1);self.assertEqual(t.starts,0)
    def test_short_readback_poison(self):
        t,b=self.backend();t.download=lambda address,size:b'bad'
        q,k,v=self.inputs(16,16,16)
        with self.assertRaises(ValueError):b.attention(q,k,v)
        self.assertTrue(b.poisoned)
        with self.assertRaises(RuntimeError):b.attention(q,k,v)
        self.assertEqual(t.starts,1)
    def test_busy_owner(self):
        t,b=self.backend();q,k,v=self.inputs(16,16,16)
        b.lock.acquire()
        try:
            with self.assertRaises(RuntimeError):b.attention(q,k,v)
        finally:b.lock.release()
        self.assertEqual(t.uploads,0)
    def test_workspace(self):
        for base,limit in ((1,24577),(0,100),(0,2**32)):
            with self.assertRaises(ValueError):AttentionBackend(EmulatedTransport(),workspace_base=base,workspace_limit=limit)

if __name__=='__main__':
    torch.set_num_threads(1)
    unittest.main()
