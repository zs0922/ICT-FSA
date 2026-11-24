"""Single-head SA01 scheduler, explicit transport and exclusive workspace ownership.

Transport supplies ordered control read32/write32 plus upload(address, bytes) and
 download(address, size)->bytes. No implicit quantization, device probing, global
allocation, reset, disk dumps or CPU fallback. This module does not authenticate
a loaded image; DescriptorPort checks SA01 capability. Caller owns device access.
"""
import threading
import time
import torch
from descriptor import TileDescriptor
from mmio import DescriptorPort
from qk_layout import pack_qk, _pack_validated_rows, _join_packed_rows
from value_layout import pack_values
from output_layout import unpack_output


class AttentionBackend:
    def __init__(self, transport, *, workspace_base, workspace_limit,
                 control_base=0x9000, clock=time.monotonic, causal_prefix=False):
        if (type(workspace_base) is not int or type(workspace_limit) is not int
                or workspace_base < 0 or workspace_base % 32
                or workspace_limit > 256*1024*1024
                or workspace_limit-workspace_base < 3*8192):
            raise ValueError('need exclusive aligned 24KiB workspace within physical 256MiB')
        if type(causal_prefix) is not bool:
            raise ValueError('causal_prefix must be an explicit bool')
        self.causal_prefix = causal_prefix
        self.transport, self.clock = transport, clock
        self.base, self.limit = workspace_base, workspace_limit
        self.port = DescriptorPort(transport, base=control_base)
        self.poisoned = False
        self.next_id = 1
        self.lock = threading.Lock()

    def attention(self, q, k, v, *, query_start=0, causal=True, timeout_seconds=10):
        """CPU Q/K FP16, V FP32 [sequence,feature]; output FP32.

        Positions are absolute and KV starts at zero. Callers crop invalid KV
        padding before calling. Empty KV produces zero output through hardware.
        This serial scheduler is a correctness baseline, not a performance claim.
        """
        if not self.lock.acquire(blocking=False):
            raise RuntimeError('backend already in use')
        try:
            return self._attention(q,k,v,query_start,causal,timeout_seconds)
        finally:
            self.lock.release()

    def grouped_attention(self, q, k, v, *, query_start=0, causal=True,
                          timeout_seconds=10):
        """BHLD GQA with explicit FP16 Q/K and FP32 V; no implicit repeat/cast.

        All batches/heads are validated before submitting the first head. The
        device workspace is serially reused under the same backend lock.
        """
        if not self.lock.acquire(blocking=False):
            raise RuntimeError('backend already in use')
        try:
            begin=self.clock()
            if self.poisoned or self.port.poisoned:
                raise RuntimeError('session poisoned; coordinated recovery required')
            if any(not isinstance(x,torch.Tensor) or x.ndim!=4 for x in (q,k,v)):
                raise ValueError('expected BHLD tensors')
            b,h,l,d=q.shape
            if (min(b,h,l)<=0 or d not in (16,64,128) or k.shape[0]!=b
                    or k.shape[1]<=0 or h%k.shape[1] or k.shape[3]!=d
                    or v.shape[:3]!=k.shape[:3] or v.shape[3] not in (16,64,128)):
                raise ValueError('incompatible batch/head/sequence/dimension')
            for x,dtype in ((q,torch.float16),(k,torch.float16),(v,torch.float32)):
                if x.device.type!='cpu' or x.dtype!=dtype:
                    raise ValueError('explicit CPU FP16 Q/K and FP32 V required')
                if not torch.isfinite(x).all() or ((x!=0)&(x.abs()<torch.finfo(dtype).tiny)).any():
                    raise ValueError('nonfinite/subnormal input unsupported')
            count=b*h*((l+15)//16)*max(1,(k.shape[2]+15)//16)
            if self.next_id+count>=2**32:
                raise ValueError('job identity space exhausted; no writes issued')
            traces=[]; batches=[]
            for batch in range(b):
                heads=[]
                # Invocation-local: never reuse across model KV mutations or batches.
                prepared_kv={}
                for head in range(h):
                    kh=head//(h//k.shape[1])
                    result,trace=self._attention(q[batch,head],k[batch,kh],v[batch,kh],
                                                query_start,causal,timeout_seconds,
                                                _group_cache=prepared_kv,_kv_key=kh)
                    heads.append(result);traces.append(trace)
                batches.append(torch.stack(heads))
            result=torch.stack(batches)
            counters={key:sum(t[key] for t in traces) for key in
                      ('submitted_tiles','completed_tiles','output_tiles','uploaded_bytes','downloaded_bytes')}
            return result, dict(execution=traces[0]['execution'],heads=b*h,
                                total_seconds=self.clock()-begin,head_traces=traces,**counters)
        finally:
            self.lock.release()

    def _attention(self,q,k,v,start,causal,timeout,*,_group_cache=None,_kv_key=None):
        import math
        if self.poisoned or self.port.poisoned:
            raise RuntimeError('session poisoned; retain workspace until coordinated recovery')
        begin=self.clock()
        if (type(start) is not int or start<0 or type(causal) is not bool
                or isinstance(timeout,bool) or not isinstance(timeout,(int,float))
                or not math.isfinite(timeout) or timeout<=0):
            raise ValueError('invalid positions/causal/timeout')
        if any(not isinstance(x,torch.Tensor) or x.ndim!=2 for x in (q,k,v)):
            raise ValueError('expected rank-two tensors')
        if q.shape[0]<=0 or k.shape[0]!=v.shape[0] or start+q.shape[0]>0xfffffff0:
            raise ValueError('invalid sequence lengths')
        # Pack every tile before any I/O so a late invalid value cannot leave
        # a partially submitted context. Explicit packing helpers check dtype,
        # finiteness, dimensions and unsupported subnormals.
        packed=[]
        if _group_cache is None:
            values=pack_values(v)
            for qi in range(0,len(q),16):
                for ki in range(0,max(1,len(k)),16):
                    packed.append((qi,ki,pack_qk(q[qi:qi+16],k[ki:ki+16]).payload))
        else:
            # grouped_attention validates every head before any I/O. Charge shared
            # preparation to its first consumer, retaining the timing boundary.
            if _kv_key not in _group_cache:
                values=pack_values(v)
                keys=[_pack_validated_rows(k[ki:ki+16],reverse=False)
                      for ki in range(0,max(1,len(k)),16)]
                _group_cache[_kv_key]=(values,keys)
            values,keys=_group_cache[_kv_key]
            for qi in range(0,len(q),16):
                query=_pack_validated_rows(q[qi:qi+16],reverse=True)
                for index,key in enumerate(keys):
                    packed.append((qi,index*16,_join_packed_rows(query,key)))
        # Experimental opt-in: validate/prepack ALL inputs before filtering so
        # invalid masked-future data cannot bypass the established public contract.
        lengths={qi:(min(len(k),start+qi+min(16,len(q)-qi))
                     if self.causal_prefix and causal else len(k))
                 for qi in range(0,len(q),16)}
        if self.causal_prefix and causal:
            packed=[(qi,ki,payload) for qi,ki,payload in packed
                    if ki < max(1,lengths[qi])]
        if self.next_id+len(packed)>=2**32:
            raise ValueError('job identity space exhausted; no writes issued')
        times={'prepare_seconds':self.clock()-begin,'upload_seconds':0.,
               'control_submit_seconds':0.,'control_wait_seconds':0.,'download_seconds':0.}
        trace={'schedule':'causal-prefix-experimental' if self.causal_prefix and causal else 'full-grid',
               'execution':getattr(self.transport,'execution_backend','unverified-transport'),
               'submitted_tiles':0,'completed_tiles':0,'output_tiles':0,
               'uploaded_bytes':0,'downloaded_bytes':0}
        out=[]; context=0
        try:
            for qi,ki,payload in packed:
                job=self.next_id;self.next_id+=1
                if ki==0:context=job
                last=ki+16>=lengths[qi]
                desc=TileDescriptor(job,context,context,q.shape[1],v.shape[1],
                    start+qi,start+len(q),ki,lengths[qi],ki==0,last,causal,
                    self.base,self.base+8192,self.base+16384,self.base,self.limit)
                # Both validation and prepacking precede each DMA operation.
                desc.validate(self.port.previous)
                vp=values.tile(ki//16)
                t=self.clock();self.transport.upload(self.base,payload)
                self.transport.upload(self.base+8192,vp)
                times['upload_seconds']+=self.clock()-t
                trace['uploaded_bytes']+=len(payload)+len(vp)
                times['control_submit_seconds']+=self.port.submit(desc)['control_submit_seconds']
                trace['submitted_tiles']+=1
                times['control_wait_seconds']+=self.port.wait(timeout_seconds=timeout)['control_wait_seconds']
                trace['completed_tiles']+=1
                if last:
                    t=self.clock();data=self.transport.download(self.base+16384,v.shape[1]*64)
                    result=unpack_output(data,v.shape[1],completed=True)
                    times['download_seconds']+=self.clock()-t
                    out.append(result[:min(16,len(q)-qi)])
                    trace['output_tiles']+=1;trace['downloaded_bytes']+=len(data)
        except BaseException:
            self.poisoned=True
            raise
        result=torch.cat(out)
        times['total_seconds']=self.clock()-begin
        return result, {'timing':times, **trace}
