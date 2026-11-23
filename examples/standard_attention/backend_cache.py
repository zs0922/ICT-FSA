"""Transactional CPU KV storage driving SA01 grouped attention, never fallback."""
import threading
import torch

class BackendKVCache:
    def __init__(self, backend, *, layers, batch, q_heads, kv_heads, head_dim, capacity):
        if any(type(x) is not int or x<=0 for x in (layers,batch,q_heads,kv_heads,capacity)):
            raise ValueError('positive integer dimensions required')
        if type(head_dim) is not int or head_dim not in (16,64,128) or q_heads%kv_heads:
            raise ValueError('unsupported head shape')
        self.backend=backend
        self.layers,self.batch,self.q_heads,self.kv_heads=layers,batch,q_heads,kv_heads
        self.head_dim,self.capacity=head_dim,capacity
        self.cache=[None]*layers
        self.lock=threading.Lock()
        self.poisoned=False

    def length(self,layer):
        if type(layer) is not int or not 0<=layer<self.layers:
            raise ValueError('invalid layer')
        state=self.cache[layer]
        return 0 if state is None else state[0].shape[2]

    @torch.no_grad()
    def append_and_attend(self,layer,q,k,v,*,query_start,timeout_seconds=10):
        if not self.lock.acquire(blocking=False):
            raise RuntimeError('cache already in use')
        try:
            if self.poisoned:raise RuntimeError('cache session poisoned')
            length=self.length(layer)
            if type(query_start) is not int or query_start!=length:
                raise ValueError('append position must equal committed layer length')
            if any(not isinstance(x,torch.Tensor) or x.ndim!=4 for x in (q,k,v)):
                raise ValueError('expected BHLD tensors')
            n=q.shape[2]
            if (n<=0 or q.shape!=(self.batch,self.q_heads,n,self.head_dim)
                    or k.shape!=(self.batch,self.kv_heads,n,self.head_dim) or v.shape!=k.shape):
                raise ValueError('incompatible new Q/K/V shapes')
            for x,dtype in ((q,torch.float16),(k,torch.float16),(v,torch.float32)):
                if x.device.type!='cpu' or x.dtype!=dtype:
                    raise ValueError('explicit CPU FP16 Q/K and FP32 V required')
                if not torch.isfinite(x).all() or ((x!=0)&(x.abs()<torch.finfo(dtype).tiny)).any():
                    raise ValueError('nonfinite/subnormal input unsupported')
            if length+n>self.capacity:raise ValueError('cache capacity exceeded')
            old=self.cache[layer]
            newk=k.detach().clone() if old is None else torch.cat((old[0],k),dim=2)
            newv=v.detach().clone() if old is None else torch.cat((old[1],v),dim=2)
            try:
                output,trace=self.backend.grouped_attention(q,newk,newv,
                    query_start=query_start,causal=True,timeout_seconds=timeout_seconds)
            except Exception:
                # Hardware may have progressed even though the CPU cache has not.
                self.poisoned=True
                raise
            self.cache[layer]=(newk,newv)
            return output,trace
        finally:
            self.lock.release()
