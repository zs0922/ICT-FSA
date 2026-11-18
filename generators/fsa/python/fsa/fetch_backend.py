"""Experimental board-memory instruction transport. Requires a NEW fetch bitstream.

IF01 is a capability, not proof of loaded image identity. The operator must
confirm the experimental export; the fixed A150 backend remains unchanged.
"""
import json
import os
from pathlib import Path
import struct
import time
from .attention_backend import FsaBackend, PersistentFPGA, sha

CAPABILITY = 0x49463031
RESERVATION = 4 * 1024 * 1024

class FetchFPGA(PersistentFPGA):
    def __init__(self, device, bdf, timeout_s, *, mem_base, mem_size,
                 submission="fetch", native_queue=None):
        if mem_base < 0 or mem_size < RESERVATION or (mem_base + mem_size) % 32:
            raise ValueError("Invalid memory aperture for instruction reservation")
        self.mem_base, self.mem_end = mem_base, mem_base + mem_size
        self.instruction_address = self.mem_end - RESERVATION
        if submission not in ("fetch", "mmio"):
            raise ValueError("submission must be fetch or mmio")
        self.submission = submission
        super().__init__(device, bdf, timeout_s, native_queue=native_queue)
        try:
            if self.MMIO.dev_mmio_read(0x50) != CAPABILITY:
                raise RuntimeError("Loaded design lacks IF01; no MMIO fallback")
        except BaseException:
            self.close()
            raise

    def _payload(self, kernel):
        words = kernel.encoded_words
        if not 1 <= len(words) <= RESERVATION // 4:
            raise ValueError("Instruction word count outside 1..1048576")
        data = kernel.encoded_bytes
        if len(data) != len(words)*4:
            raise ValueError("Packed instruction length mismatch")
        # The immutable plan compiler supplies both representations. Check bytes
        # rather than silently trusting externally constructed kernel objects.
        if data != struct.pack('<' + str(len(words)) + 'I', *words):
            raise ValueError("Packed instruction content mismatch")
        for tensor in (*kernel.input, kernel.output):
            address, size = tensor.data_ptr, tensor.size
            if size <= 0 or not self.mem_base <= address < address+size <= self.instruction_address:
                raise ValueError("Tensor outside aperture or overlaps reserved instruction region")
            if tensor.data is not None and len(tensor.data) != size:
                raise ValueError("Tensor byte length mismatch")
        return data + bytes((-len(data)) % 32)

    def execute(self, kernel):
        if self.closed or self.failed:
            raise RuntimeError("Session closed/poisoned; no automatic reset")
        start = time.perf_counter()
        self.last_record = dict(status="validating", timings={})
        try:
            payload = self._payload(kernel)  # All range checks before device writes.
        except Exception as exc:
            self.last_record.update(status="rejected_before_io", error=repr(exc))
            raise
        timings = {"instruction_pack_validate_s": time.perf_counter()-start}
        deadline = start+self.timeout_s
        self.last_record = dict(status="started", timings=timings)
        def check_deadline():
            if time.perf_counter() > deadline:
                raise TimeoutError("Fetch task deadline exceeded")
        def upload(address, data):
            os.lseek(self.write_fd, address, os.SEEK_SET)
            if os.write(self.write_fd, data) != len(data):
                raise IOError("Short DMA write; task not safely completed")
            check_deadline()
        rd, wr = self.MMIO.dev_mmio_read, self.MMIO.dev_mmio_write
        try:
            if rd(0x50) != CAPABILITY or rd(self.STATE_OFFSET) not in (0,2) or rd(0x44)&5:
                raise RuntimeError("Device busy/faulted or missing IF01; no automatic reset")
            if getattr(self, "submission", "fetch") == "mmio":
                wr(0x34,0)
                if rd(0x34)!=0:
                    raise RuntimeError("MMIO mode readback mismatch")
                output,record=super().execute(kernel)
                record['timings']['instruction_upload_s']=0.0
                record['timings']['engine_total_s']=time.perf_counter()-start
                record.update(status="completed",submission_mode="mmio",clock_mhz_assumed=150)
                self.last_record=record
                return output,record
            t=time.perf_counter(); input_bytes=0
            for tensor in kernel.input:
                if tensor.data is not None:
                    data=bytes(tensor.data); upload(tensor.data_ptr,data); input_bytes+=len(data)
            timings["input_dma_s"]=time.perf_counter()-t
            t=time.perf_counter(); upload(self.instruction_address,payload)
            timings["instruction_upload_s"]=time.perf_counter()-t
            t=time.perf_counter()
            wr(0x34,1); wr(0x38,self.instruction_address & 0xffffffff)
            wr(0x3c,self.instruction_address >> 32); wr(0x40,len(kernel.encoded_words))
            if (rd(0x34),rd(0x38),rd(0x3c),rd(0x40)) != (1,self.instruction_address&0xffffffff,self.instruction_address>>32,len(kernel.encoded_words)):
                raise RuntimeError("Descriptor readback mismatch")
            check_deadline(); wr(self.SET_ACTIVE_OFFSET,0xffffffff); self.submitted_tasks+=1
            timings["descriptor_submit_s"]=time.perf_counter()-t
            t=time.perf_counter()
            while True:
                check_deadline()
                state=rd(self.STATE_OFFSET); status=rd(0x44)
                if status&4:
                    raise RuntimeError("Instruction fetch fault; reset/recovery required")
                if state==2: break
                if state!=1:
                    raise RuntimeError("Activation failed or unexpected state")
            if status != 2 or rd(0x48) != len(kernel.encoded_words):
                raise RuntimeError("Task done without exact instruction emission")
            timings["completion_wait_s"]=time.perf_counter()-t
            counters={n:int(rd(a)) for n,a in (
                ("execTime",12),("mxBubble",16),("mxActive",20),("dmaActive",24),
                ("rawInst",28),("mxInst",32),("dmaInst",36),("fence",40),("enq",44),("deq",48),
                ("fetchEmpty",0x4c),("frontendEmpty",0x54),("mxSemWait",0x58),("dmaDecodeBlocked",0x5c))}
            if counters['rawInst'] != len(kernel.encoded_words):
                raise RuntimeError("Decoded instruction count mismatch")
            t=time.perf_counter(); output=kernel.output
            os.lseek(self.read_fd,output.data_ptr,os.SEEK_SET)
            output.data=os.read(self.read_fd,output.size)
            if len(output.data)!=output.size: raise IOError("Short DMA read")
            timings["output_dma_s"]=time.perf_counter()-t
            check_deadline(); timings["engine_total_s"]=time.perf_counter()-start
            record=dict(status="completed",timings=timings,counters=counters,
                input_bytes=input_bytes,output_bytes=output.size,instruction_bytes=len(kernel.encoded_bytes),
                instruction_upload_bytes=len(payload),instruction_address=self.instruction_address,
                hardware_ms=counters['execTime']/150000,clock_mhz_assumed=150,
                completion_boundary="AXI B responses + stop fence",submission_mode="board-memory-fetch")
            self.last_record=record
            return output,record
        except BaseException as exc:
            self.failed=True; self.last_record.update(status="failed",error=repr(exc)); raise

class FetchBackend(FsaBackend):
    serialize_output_store = True

    def __init__(self, *, submission="fetch", **kwargs):
        if submission not in ("fetch","mmio"):
            raise ValueError("submission must be fetch or mmio")
        if submission=="fetch" and kwargs.get('native_library') is not None:
            raise ValueError("Native per-word MMIO is not used by fetch transport")
        self._submission=submission
        super().__init__(**kwargs)
        self.submission_mode="board-memory-fetch" if submission=="fetch" else "mmio-"+self.submission_mode

    def _verify_export(self, export):
        export=Path(export).resolve()
        manifest=json.loads((export/'experiment.json').read_text())
        if (manifest.get('profile'),manifest.get('clock_mhz'),manifest.get('status'),
            manifest.get('instruction_fetch'),manifest.get('store_completion')) != (
            'A150-APB100-IFETCH',150,'exported',True,'axi-b-v1'):
            raise ValueError("Require experimental IFETCH export with AXI-B completion; old A150 is incompatible")
        for kind in ('bitstream','config'):
            path=(export/manifest[kind]['path']).resolve()
            if not path.is_relative_to(export) or sha(path)!=manifest[kind]['sha256']:
                raise ValueError(f"{kind} export integrity mismatch")
        # File hashes do not attest what the operator loaded on the board.
        return export/manifest['config']['path']

    def _make_engine(self, device,bdf,timeout_s,native):
        cfg=json.loads(self.config_path.read_text())
        if (cfg['sa_rows'],cfg['sa_cols'],cfg['e_type'],cfg['a_type']) != (16,16,'fp16','fp32'):
            raise ValueError("Require 16x16 fp16/fp32 configuration")
        return FetchFPGA(device,bdf,timeout_s,mem_base=cfg['mem_base'],mem_size=cfg['mem_size'],
                         submission=self._submission,native_queue=native)
