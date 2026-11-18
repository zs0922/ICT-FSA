"""Serial attention runtime for the unchanged A150 bitstream. No fallback."""
from collections import OrderedDict
import fcntl
import hashlib
import json
import math
import os
import re
import time
import sys
import uuid
import weakref
import struct
from pathlib import Path
import numpy as np
from .config import runtime_scope, runtime_lock_scope
from .engine import FPGA
from .attention_plan import COMPILER_VERSION, TensorLayout, CompiledAttentionPlan

BASE = "1e07e6b09422435ce2914cbbb8a34bf793df708b"
BIT_SHA = "773f587557a285933fd11440824e1dd30bdde7602db2bf4e5a0d91ee17020b11"
CONFIG_SHA = "d8c3330d60ee335601401365e6fa4de774b53bb099dccc0afd464048b262a6ba"

def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()

def validate(q, k, v, causal=False, mask=None, scale=None):
    if causal or mask is not None:
        raise ValueError("A150 backend has no causal/padding mask; no fallback")
    if scale is not None and scale != 0.25:
        raise ValueError("Only fixed d=16 scale=1/sqrt(16)=0.25 is supported")
    for name, a in zip(("q", "k", "v"), (q,k,v)):
        if not isinstance(a, np.ndarray) or a.dtype != np.float16:
            raise TypeError(f"{name} must be a float16 numpy array")
        if a.ndim != 2 or a.shape[1] != 16 or not 16 <= a.shape[0] <= 1024 or a.shape[0] % 16:
            raise ValueError(f"{name}: require [16..1024 multiple of 16, 16]")
        if not a.flags.c_contiguous or not np.isfinite(a).all():
            raise ValueError(f"{name}: require contiguous finite input")
    if k.shape != v.shape:
        raise ValueError("K and V shape must match")

def verify_export(export):
    export = Path(export).resolve()
    m = json.loads((export/"experiment.json").read_text())
    if (m["profile"], m["clock_mhz"], m["source"]["commit"], m["status"]) != ("A150-APB100",150,BASE,"exported"):
        raise ValueError("Not the fixed A150 baseline export")
    for kind, expected in (("bitstream",BIT_SHA),("config",CONFIG_SHA)):
        p = (export/m[kind]["path"]).resolve()
        if not p.is_relative_to(export) or m[kind]["sha256"] != expected or sha(p) != expected:
            raise ValueError(f"{kind} identity mismatch")
    return export/m["config"]["path"]

class PersistentFPGA(FPGA):
    """Reuse legacy register definitions/MMIO with persistent DMA descriptors."""
    def __init__(self, device, bdf, timeout_s, native_queue=None):
        self.native_queue = native_queue
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("timeout_s must be positive and finite")
        if not re.fullmatch(r"xdma[0-9]+",device) or not re.fullmatch(r"[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]",bdf):
            raise ValueError("Invalid device or PCI BDF")
        for suffix in ("user","c2h_0","h2c_0"):
            p=Path("/sys/class/xdma")/f"{device}_{suffix}"/"device"
            if not p.exists() or bdf.lower() not in str(p.resolve()).lower().split("/"):
                raise ValueError(f"Device mapping mismatch: {p}")
        self.read_fd = self.write_fd = None
        super().__init__(f"/dev/{device}_user",f"/dev/{device}_c2h_0",f"/dev/{device}_h2c_0")
        try:
            # Cooperative lock; legacy tools do not honor this lock.
            fcntl.flock(self.MMIO.fd, fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.read_fd=os.open(self.mem_read_dev,os.O_RDWR)
            self.write_fd=os.open(self.mem_write_dev,os.O_RDWR)
        except BaseException:
            self.close()
            raise
        self.timeout_s=timeout_s
        self.failed=False
        self.closed=False
        self.submitted_tasks=0
        self.last_record={}

    def execute(self,kernel):
        if self.closed or self.failed:
            raise RuntimeError("Session closed/poisoned; inspect device before reopening")
        t=time.perf_counter(); timings={}
        words=getattr(kernel,"encoded_words",None)
        if words is None:
            words=tuple(word for inst in kernel.instructions for word in inst.to_ui32_list())
        timings["instruction_encode_s"]=time.perf_counter()-t
        start=time.perf_counter()
        self.last_record=dict(status="started",timings=timings)
        deadline=start+self.timeout_s
        try:
            if self.MMIO.dev_mmio_read(self.STATE_OFFSET) not in (0,2):
                raise RuntimeError("Device is not idle/done; no automatic reset")
            t=time.perf_counter(); upload=0
            for tensor in kernel.input:
                if tensor.data is not None:
                    data=bytes(tensor.data)
                    os.lseek(self.write_fd,tensor.data_ptr,os.SEEK_SET)
                    if os.write(self.write_fd,data)!=len(data):
                        raise IOError("Short DMA write")
                    upload+=len(data)
            timings["input_dma_s"]=time.perf_counter()-t
            t=time.perf_counter()
            self.MMIO.dev_mmio_write(self.SET_ACTIVE_OFFSET,0xffffffff)
            self.submitted_tasks+=1
            if self.MMIO.dev_mmio_read(self.STATE_OFFSET)!=1:
                raise RuntimeError("Activation failed")
            timings["activate_s"]=time.perf_counter()-t
            t=time.perf_counter()
            # Checks between chunks cannot interrupt a blocked PCIe MMIO store.
            for i in range(0,len(words),1024):
                if time.perf_counter()>deadline:
                    raise TimeoutError("Instruction submission deadline exceeded")
                if getattr(self,"native_queue",None) is None:
                    self.MMIO.dev_queue_mmio_write(self.INST_QUEUE_OFFSET,words[i:i+1024])
                else:
                    self.native_queue.write(self.MMIO,self.INST_QUEUE_OFFSET,
                                            kernel.encoded_bytes,i,min(1024,len(words)-i))
            timings["instruction_submit_s"]=time.perf_counter()-t
            t=time.perf_counter()
            while self.MMIO.dev_mmio_read(self.STATE_OFFSET)!=2:
                if time.perf_counter()>deadline:
                    raise TimeoutError("Completion deadline exceeded")
            timings["completion_wait_s"]=time.perf_counter()-t
            counters={n:int(self.MMIO.dev_mmio_read(a)) for n,a in
                      (("execTime",12),("mxBubble",16),("mxActive",20),("dmaActive",24),
                       ("rawInst",28),("mxInst",32),("dmaInst",36),("fence",40),("enq",44),("deq",48))}
            t=time.perf_counter()
            output=kernel.output
            os.lseek(self.read_fd,output.data_ptr,os.SEEK_SET)
            output.data=os.read(self.read_fd,output.size)
            if len(output.data)!=output.size:
                raise IOError("Short DMA read")
            timings["output_dma_s"]=time.perf_counter()-t
            return output,dict(timings=timings,counters=counters,input_bytes=upload,
                               output_bytes=output.size,instruction_bytes=len(words)*4,
                               hardware_ms=counters["execTime"]/150000)
        except BaseException as exc:
            self.failed=True
            self.last_record.update(status="failed",error=repr(exc))
            raise

    def close(self):
        for name in ("read_fd","write_fd"):
            fd=getattr(self,name,None)
            if fd is not None:
                os.close(fd);setattr(self,name,None)
        if hasattr(self,"MMIO"):
            self.MMIO.close()
        self.closed=True

class FsaBackend:
    serialize_output_store = False

    def _verify_export(self, export):
        return verify_export(export)

    def _make_engine(self, device, bdf, timeout_s, native):
        return PersistentFPGA(device,bdf,timeout_s,native_queue=native)

    def __init__(self, *, export, device, bdf, loaded_confirmation, timeout_s=60,
                 cache_capacity=8, encoder="legacy", cache_max_bytes=32*1024*1024, native_library=None):
        if not loaded_confirmation or not loaded_confirmation.strip():
            raise ValueError("Explicit operator confirmation of loaded A150 required")
        if type(cache_capacity) is not int or cache_capacity < 0:
            raise ValueError("cache_capacity must be a nonnegative integer")
        if type(cache_max_bytes) is not int or cache_max_bytes < 0:
            raise ValueError("cache_max_bytes must be a nonnegative integer")
        if encoder not in ("legacy", "fast"):
            raise ValueError("encoder must be legacy or fast")
        self.config_path=self._verify_export(export)
        self.config_sha=sha(self.config_path)
        self._owner=uuid.uuid4().hex
        self._issued_plans=weakref.WeakValueDictionary()
        native=None
        if native_library is not None:
            from .native_queue import NativeQueue
            native=NativeQueue(native_library)
        self.submission_mode="native" if native else "python"
        self.engine=self._make_engine(device,bdf,timeout_s,native)
        self.records=[];self.fpga_calls=0;self.fallback_calls=0
        self.loaded_confirmation=loaded_confirmation
        self.cache_capacity=cache_capacity;self.encoder=encoder
        self.cache_max_bytes=cache_max_bytes;self._cache_bytes=0
        self._plans=OrderedDict()
        self._stats=dict(hits=0,misses=0,compiles=0,evictions=0,build_s=0.,encode_s=0.)

    def cache_info(self):
        return dict(self._stats,size=len(self._plans),capacity=self.cache_capacity,
                    bytes=self._cache_bytes,max_bytes=self.cache_max_bytes)

    def clear_cache(self):
        with runtime_lock_scope():
            self._plans.clear();self._cache_bytes=0

    def _key(self,q_len,kv_len,head_dim=16,dtype=np.float16,
             causal=False,mask=None,scale=None):
        if causal or mask is not None:
            raise ValueError("A150 backend has no causal/padding mask; no fallback")
        if scale is not None and scale != 0.25:
            raise ValueError("Only scale=0.25 supported")
        if head_dim != 16 or np.dtype(dtype) != np.dtype(np.float16):
            raise ValueError("Only head_dim=16 and float16 supported")
        if any(type(n) is not int or n < 16 or n > 1024 or n % 16 for n in (q_len,kv_len)):
            raise ValueError("Lengths must be integers, 16..1024, multiples of 16")
        if sha(self.config_path)!=self.config_sha:
            raise ValueError("Configuration changed after verified session initialization")
        return (self.config_sha,COMPILER_VERSION,self.encoder,q_len,kv_len,16,
                "float16","C/QK-V-transpose",0.25,"unmasked",self.serialize_output_store)

    def _available(self):
        if self.engine.closed or self.engine.failed:
            raise RuntimeError("Session unavailable")

    def _prepare(self,key):
        if key in self._plans:
            self._stats["hits"]+=1
            self._plans.move_to_end(key)
            return self._plans[key],True
        self._stats["misses"]+=1
        import fsa as F
        from main import scaled_dot_product_attention
        t=time.perf_counter()
        q=np.zeros((key[3],16),dtype=np.float16)
        k=np.zeros((key[4],16),dtype=np.float16)
        kernel=scaled_dot_product_attention(F.from_numpy(q),F.from_numpy(k),F.from_numpy(k.T),16,16,
                                            serialize_output_store=self.serialize_output_store)
        build=time.perf_counter()-t
        if len(kernel.input)!=4 or kernel.input[3] is not kernel.output:
            raise RuntimeError("Compiler allocation layout changed; update plan binder")
        t=time.perf_counter()
        if self.encoder=="fast":
            from .fast_encode import encode_instructions
            words=tuple(encode_instructions(kernel.instructions))
        else:
            words=tuple(word for inst in kernel.instructions for word in inst.to_ui32_list())
        packed=struct.pack("<"+str(len(words))+"I",*words)
        encode=time.perf_counter()-t
        plan=CompiledAttentionPlan(key,self._owner,words,tuple(TensorLayout.of(x) for x in kernel.input),
                                   TensorLayout.of(kernel.output),build,encode,packed)
        self._issued_plans[id(plan)]=plan
        self._stats["compiles"]+=1
        self._stats["build_s"]+=build;self._stats["encode_s"]+=encode
        size=self._plan_bytes(plan)
        if self.cache_capacity and size<=self.cache_max_bytes:
            while self._plans and (len(self._plans)>=self.cache_capacity or self._cache_bytes+size>self.cache_max_bytes):
                _,old=self._plans.popitem(last=False)
                self._cache_bytes-=self._plan_bytes(old);self._stats["evictions"]+=1
            self._plans[key]=plan;self._cache_bytes+=size
        return plan,False

    @staticmethod
    def _plan_bytes(plan):
        # Conservatively count Python objects, including tuple-held integers.
        seen=set()
        def size(obj):
            if id(obj) in seen:return 0
            seen.add(id(obj));n=sys.getsizeof(obj)
            if isinstance(obj,(tuple,list)):n+=sum(size(x) for x in obj)
            elif hasattr(obj,"__dict__"):n+=size(vars(obj))
            elif isinstance(obj,dict):n+=sum(size(k)+size(v) for k,v in obj.items())
            return n
        return size(plan)

    def prepare(self,q_len,kv_len,head_dim=16,dtype=np.float16,*,causal=False,mask=None,scale=None):
        """Compile without device I/O. Global lock also protects allocator and LRU."""
        self._available()
        with runtime_scope(self.config_path):
            key=self._key(q_len,kv_len,head_dim,dtype,causal,mask,scale)
            return self._prepare(key)[0]

    def _execute(self,plan,q,k,v,start,cache_hit,build=0.,encode=0.,plan_reused=False):
        import fsa as F
        t=time.perf_counter();kernel=plan.bind(q,k,v);bind=time.perf_counter()-t
        try:
            result,record=self.engine.execute(kernel)
        except BaseException:
            self.records.append(dict(path="fpga", **getattr(self.engine,"last_record",{"status":"failed"})))
            raise
        actual=np.array(F.to_numpy(result).T,dtype=np.float32,order="C",copy=True)
        self.fpga_calls+=1
        record.setdefault("timings",{})["instruction_encode_s"]=encode
        record["timings"]["plan_bind_s"]=bind
        record.update(path="fpga",instruction_build_s=build,backend_s=time.perf_counter()-start,
                      q_shape=list(q.shape),kv_shape=list(k.shape),fpga_call=self.fpga_calls,
                      cache_hit=cache_hit,plan_reused=plan_reused,encoder=self.encoder,
                      submission_mode=self.submission_mode,cache=self.cache_info())
        self.records.append(record)
        return actual

    def execute(self,plan,q,k,v):
        start=time.perf_counter()
        validate(q,k,v);self._available()
        # Lock remains held through DMA/output even for an already compiled plan.
        with runtime_scope(self.config_path):
            if not isinstance(plan,CompiledAttentionPlan) or self._issued_plans.get(id(plan)) is not plan or plan.owner!=self._owner or plan.key!=self._key(q.shape[0],k.shape[0]):
                raise ValueError("Plan does not match inputs, configuration or compiler")
            return self._execute(plan,q,k,v,start,False,plan_reused=True)

    def attention(self,q,k,v,*,causal=False,mask=None,scale=None):
        start=time.perf_counter()
        validate(q,k,v,causal,mask,scale);self._available()
        with runtime_scope(self.config_path):
            key=self._key(q.shape[0],k.shape[0],causal=causal,mask=mask,scale=scale)
            plan,hit=self._prepare(key)
            return self._execute(plan,q,k,v,start,hit,
                                 0. if hit else plan.build_s,0. if hit else plan.encode_s,plan_reused=hit)

    def close(self):
        with runtime_lock_scope():
            self.engine.close()
    def __enter__(self): return self
    def __exit__(self,*args): self.close()

class ReferenceBackend:
    def __init__(self,kind="torch"):
        if kind not in ("torch","easyfloat"):
            raise ValueError(kind)
        self.kind=kind;self.records=[];self.fpga_calls=0;self.fallback_calls=0
    def attention(self,q,k,v,*,causal=False,mask=None,scale=None):
        validate(q,k,v,causal,mask,scale)
        t=time.perf_counter()
        if self.kind=="torch":
            import torch
            # FP32 computation, explicit FP16 operand quantization by API contract.
            with torch.inference_mode():
                out=torch.nn.functional.scaled_dot_product_attention(
                    *[torch.from_numpy(a).float() for a in (q,k,v)],scale=0.25).numpy()
        else:
            from main import ref_pyeasyfloat
            out=ref_pyeasyfloat(q,k,v,16,16,False)
        self.records.append(dict(path=self.kind,backend_s=time.perf_counter()-t))
        return np.ascontiguousarray(out,dtype=np.float32)
    def close(self): pass
