"""Optional explicit native FIFO writer, preserving existing libc MMIO mappings."""
import ctypes
import platform
import sys
from pathlib import Path

class NativeQueue:
    def __init__(self, library):
        if sys.platform != 'linux' or platform.machine() != 'x86_64' or sys.byteorder != 'little':
            raise RuntimeError('Native queue requires Linux little-endian x86_64')
        self.path = Path(library).resolve(strict=True)
        self.lib = ctypes.CDLL(str(self.path))
        self.lib.fsa_queue_abi.restype = ctypes.c_int
        self.lib.fsa_queue_abi.argtypes = []
        if self.lib.fsa_queue_abi() != 1:
            raise ValueError('Native queue ABI mismatch')
        self.lib.fsa_queue_store.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]
        self.lib.fsa_queue_store.restype = None

    def write(self, mmio, addr, packed, start, count):
        if type(packed) is not bytes or len(packed) % 4:
            raise ValueError('Packed words must be immutable bytes, multiple of four')
        if min(start, count, addr) < 0 or addr % 4 or (start+count)*4 > len(packed):
            raise ValueError('Invalid FIFO range/alignment')
        if not count:
            return
        ptr, offset = mmio._map_page(addr)
        if offset + 4 > mmio.page_size:
            raise ValueError('FIFO crosses page boundary')
        source = ctypes.cast(ctypes.c_char_p(packed), ctypes.c_void_p).value
        self.lib.fsa_queue_store(ptr+offset, source+4*start, count)
