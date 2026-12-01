"""Explicit NM37 XDMA transport. Construction accesses hardware; no auto discovery.

mmap cannot surface every AXI SLVERR. DescriptorPort readback/status checks are
mandatory. A returned value or file hash does not authenticate the loaded bit.
External exclusive ownership and operator-confirmed programming are prerequisites.
"""
import fcntl
import importlib.util
import os
from pathlib import Path
import re
import stat

class XDMATransport:
    observable_write_response=False
    execution_backend='xdma-sa01-unverified-image'

    def __init__(self, *, device, bdf, mmio_module, workspace_base, workspace_limit, native_shadow_library=None,
                 enable_metrics=False):
        if type(enable_metrics) is not bool:
            raise ValueError('enable_metrics must be an explicit bool')
        self.enable_metrics = enable_metrics
        if not re.fullmatch(r'xdma[0-9]+',device) or not re.fullmatch(r'[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]',bdf):
            raise ValueError('explicit xdmaN and canonical lowercase BDF required')
        if (type(workspace_base) is not int or type(workspace_limit) is not int
                or workspace_base<0 or workspace_base%32 or workspace_limit%32
                or not workspace_base<workspace_limit<=256*1024*1024):
            raise ValueError('invalid workspace')
        for suffix in ('user','h2c_0','c2h_0'):
            node=Path('/dev')/f'{device}_{suffix}'
            mapping=Path('/sys/class/xdma')/node.name/'device'
            if not mapping.exists() or bdf not in mapping.resolve().parts:
                raise RuntimeError(f'device BDF mapping mismatch: {mapping}')
            if not stat.S_ISCHR(node.stat().st_mode):raise RuntimeError(f'not character device: {node}')
        spec=importlib.util.spec_from_file_location('sa01_explicit_mmio',Path(mmio_module).resolve(strict=True))
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        self.native_shadow=None
        if native_shadow_library is not None:
            from native_shadow import load
            self.native_shadow=load(native_shadow_library)
            self.write_shadow_checked=self._write_shadow_checked
        self.mmio=None;self.read_fd=self.write_fd=None;self.poisoned=False;self.closed=False
        self.base,self.limit=workspace_base,workspace_limit
        try:
            self.mmio=module.MMIO(f'/dev/{device}_user')
            # Advisory only: old clients may ignore flock. Operator exclusivity
            # is still required; this coordinates clients using this transport.
            fcntl.flock(self.mmio.fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.read_fd=os.open(f'/dev/{device}_c2h_0',os.O_RDWR)
            self.write_fd=os.open(f'/dev/{device}_h2c_0',os.O_RDWR)
        except BaseException:
            self.close();raise

    def _healthy(self):
        if self.closed or self.poisoned:raise RuntimeError('transport closed/poisoned; no retry')
    def read32(self,address):
        self._healthy()
        if type(address) is not int or address%4 or not 0x9000<=address<0x9100:
            raise ValueError('outside SA01 control page')
        try:return self.mmio.dev_mmio_read(address,'w')
        except BaseException:self.poisoned=True;raise
    def write32(self,address,value):
        self._healthy()
        metrics_allowed = (getattr(self,'enable_metrics',False) and
                           ((address==0x902c and value in (1,2)) or
                            (address==0x9030 and type(value) is int and 0<=value<72)))
        if (type(address) is not int or address%4 or not
                (address==0x900c or 0x9080<=address<=0x90e4 or metrics_allowed)
                or type(value) is not int or not 0<=value<=0xffffffff):
            raise ValueError('invalid SA01 write')
        try:self.mmio.dev_mmio_write(address,value,'w')
        except BaseException:self.poisoned=True;raise
    def _write_shadow_checked(self,address,payload):
        self._healthy()
        if address!=0x9080 or type(payload) is not bytes or len(payload)!=104:
            raise ValueError('exact SA01 shadow and packed descriptor required')
        try:
            pointer,offset=self.mmio._map_page(address)
            if offset+104>self.mmio.page_size:raise ValueError('shadow crosses MMIO mapping')
            self.native_shadow.write_shadow(pointer+offset,payload)
        except BaseException:self.poisoned=True;raise

    def _span(self,address,size):
        self._healthy()
        if (type(address) is not int or type(size) is not int or address%32 or size<=0
                or size%32 or address<self.base or address+size>self.limit):
            raise ValueError('DMA outside aligned owned workspace')
    def upload(self,address,payload):
        if type(payload) is not bytes:raise TypeError('immutable bytes required')
        self._span(address,len(payload))
        try:
            written=os.pwrite(self.write_fd,payload,address)
            if written!=len(payload):raise OSError(f'short DMA write {written}/{len(payload)}; no retry')
        except BaseException:self.poisoned=True;raise
    def download(self,address,size):
        self._span(address,size)
        try:
            data=os.pread(self.read_fd,size,address)
            if len(data)!=size:raise OSError(f'short DMA read {len(data)}/{size}; no retry')
            return data
        except BaseException:self.poisoned=True;raise
    def close(self):
        # Closing file handles does NOT cancel attention or free/reassign device
        # workspace. Caller must retain its reservation after an execution fault.
        self.closed=True
        for name in ('read_fd','write_fd'):
            fd=getattr(self,name,None)
            if fd is not None:
                os.close(fd);setattr(self,name,None)
        if self.mmio is not None:self.mmio.close();self.mmio=None
