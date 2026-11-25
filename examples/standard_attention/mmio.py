"""Experimental SA01 page protocol. No board address or device is assumed.

The caller supplies an exclusively owned transport with ordered read32/write32
operations. Transports without observable AXI write responses must declare
observable_write_response=False: shadow writes are read back and START/ACK
are checked through endpoint state. This detects state mismatches, not every
bus fault. No reset, retry or CPU fallback.
"""
import math
import struct
import time
from descriptor import TileDescriptor

CAPABILITY = 0x53413031
VERSION = 1
CAP, ABI, STATUS, COMMAND = 0x00, 0x04, 0x08, 0x0c
SUBMITTED_JOB, COMPLETED_JOB, ERROR_CODE = 0x10, 0x14, 0x18
SHADOW = 0x80
BUSY, PENDING, DONE, ERROR = 1, 2, 4, 8
START, ACK = 1, 2


def pack_descriptor(descriptor: TileDescriptor, previous=None) -> bytes:
    """26 little-endian words, validated before any I/O; five reserved zeros."""
    descriptor.validate(previous)
    d = descriptor
    words = [d.head_dim, d.value_dim,
             int(d.fresh) | int(d.last_tile) << 1 | int(d.causal) << 2,
             d.query_base, d.query_end, d.key_base, d.kv_length]
    for value in (d.qk_address, d.value_address, d.output_address,
                  d.memory_base, d.memory_limit, d.q_identity):
        words.extend((value & 0xffffffff, value >> 32))
    words.extend((d.job_id, d.context_id, 0, 0, 0, 0, 0))
    return struct.pack('<26I', *words)


class DescriptorPort:
    """Single-owner control client. A timeout poisons reuse, never cancels DMA.

    Keep input/output allocations alive until externally established quiescence
    after any error. Instantiate a new client only after coordinated recovery;
    merely constructing a new Python object does not reset hardware history.
    """
    def __init__(self, transport, *, base, clock=time.monotonic, sleep=time.sleep):
        if type(base) is not int or base < 0 or base % 256:
            raise ValueError('base must be an explicit nonnegative 256-byte-aligned address')
        self.transport, self.base = transport, base
        self.clock, self.sleep = clock, sleep
        self.previous = None
        self.inflight = None
        self.poisoned = False
        if self._read(CAP) != CAPABILITY or self._read(ABI) != VERSION:
            raise RuntimeError('SA01 capability/version mismatch; no writes issued')
        if self._read(STATUS) & (BUSY | PENDING | DONE | ERROR):
            raise RuntimeError('endpoint not clean/idle; do not clear another owner\'s result')

    def _read(self, offset):
        value = self.transport.read32(self.base + offset)
        if type(value) is not int or not 0 <= value <= 0xffffffff:
            raise RuntimeError('transport returned a non-uint32 value')
        return value

    def _write(self, offset, value):
        self.transport.write32(self.base + offset, value)

    def submit(self, descriptor):
        if self.poisoned or self.inflight is not None:
            raise RuntimeError('client faulted or already owns an in-flight descriptor')
        payload = pack_descriptor(descriptor, self.previous)
        start = self.clock()
        try:
            if self._read(STATUS) & (BUSY | PENDING | DONE | ERROR):
                raise RuntimeError('endpoint is not idle')
            batch=getattr(self.transport, 'write_shadow_checked', None)
            if batch is not None:
                batch(self.base + SHADOW, payload)
            else:
                for i, value in enumerate(struct.unpack('<26I', payload)):
                    offset=SHADOW + 4*i
                    self._write(offset, value)
                    if not getattr(self.transport, 'observable_write_response', True):
                        if self._read(offset) != value:
                            raise RuntimeError('descriptor shadow readback mismatch; START not issued')
            # After this point even a transport failure may leave hardware active.
            self.inflight = descriptor
            self._write(COMMAND, START)
            if self._read(SUBMITTED_JOB) != descriptor.job_id:
                raise RuntimeError('submitted job ID mismatch')
            if not getattr(self.transport, 'observable_write_response', True):
                if not self._read(STATUS) & (BUSY | PENDING | DONE | ERROR):
                    raise RuntimeError('START has no observable endpoint state')
        except BaseException:
            # Catchable cancellation must not permit reuse of outstanding DMA.
            self.poisoned = True
            raise
        return {'control_submit_seconds': self.clock() - start}

    def wait(self, *, timeout_seconds, poll_seconds=0.0001):
        if (not isinstance(timeout_seconds, (int, float)) or isinstance(timeout_seconds, bool)
                or not math.isfinite(timeout_seconds) or timeout_seconds <= 0
                or not isinstance(poll_seconds, (int, float)) or isinstance(poll_seconds, bool)
                or not math.isfinite(poll_seconds) or poll_seconds < 0):
            raise ValueError('timeout must be finite and positive; poll interval finite and nonnegative')
        if self.poisoned or self.inflight is None:
            raise RuntimeError('no healthy in-flight descriptor')
        start = self.clock()
        try:
            while True:
                status = self._read(STATUS)
                if status & ERROR:
                    raise RuntimeError(f'attention endpoint error code {self._read(ERROR_CODE)}; reset/recovery required')
                if status & DONE:
                    if status & (BUSY | PENDING):
                        raise RuntimeError('inconsistent completion state')
                    if self._read(COMPLETED_JOB) != self.inflight.job_id:
                        raise RuntimeError('completion job ID mismatch')
                    completed = self.inflight
                    self._write(COMMAND, ACK)
                    if self._read(STATUS) & (BUSY | PENDING | DONE | ERROR):
                        raise RuntimeError('completion acknowledgement failed')
                    self.previous, self.inflight = completed, None
                    return {'job_id': completed.job_id,
                            'control_wait_seconds': self.clock() - start}
                elapsed = self.clock() - start
                if elapsed >= timeout_seconds:
                    raise TimeoutError('attention wait timed out; task not canceled, retain allocations')
                self.sleep(min(poll_seconds, timeout_seconds - elapsed))
        except BaseException:
            # Catchable cancellation must not permit reuse of outstanding DMA.
            self.poisoned = True
            raise
