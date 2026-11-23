"""Host checks for the experimental autonomous tile descriptor, not a MMIO ABI.

`previous` must be the last SUCCESSFULLY completed tile, never merely a submitted
one. Context identities and memory limits are caller assertions: this module
cannot authenticate device allocations, immutable Q contents or board identity.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class TileDescriptor:
    job_id: int
    context_id: int
    q_identity: int
    head_dim: int
    value_dim: int
    query_base: int
    query_end: int
    key_base: int
    kv_length: int
    fresh: bool
    last_tile: bool
    causal: bool
    qk_address: int
    value_address: int
    output_address: int
    memory_base: int
    memory_limit: int  # exclusive; uint64, so 2**64 cannot be represented

    def validate(self, previous=None):
        for name in ('job_id', 'context_id', 'query_base', 'query_end', 'key_base', 'kv_length'):
            value = getattr(self, name)
            if type(value) is not int or not 0 <= value < 2**32:
                raise ValueError(f'{name}: expected uint32')
        for name in ('q_identity', 'qk_address', 'value_address', 'output_address', 'memory_base', 'memory_limit'):
            value = getattr(self, name)
            if type(value) is not int or not 0 <= value < 2**64:
                raise ValueError(f'{name}: expected uint64')
        for name in ('fresh', 'last_tile', 'causal'):
            if type(getattr(self, name)) is not bool:
                raise ValueError(f'{name}: expected bool')
        if any(type(d) is not int or d not in (16, 64, 128) for d in (self.head_dim, self.value_dim)):
            raise ValueError('unsupported head/value dimension')
        if self.query_base > self.query_end or max(self.query_base, self.key_base) > 0xfffffff0:
            raise ValueError('invalid query range or position overflow')
        if self.last_tile != (self.key_base + 16 >= self.kv_length):
            raise ValueError('incorrect last_tile')
        if (self.fresh and self.key_base != 0) or (self.kv_length and self.key_base >= self.kv_length) or (not self.kv_length and self.key_base != 0):
            raise ValueError('invalid key tile')
        if self.memory_base >= self.memory_limit:
            raise ValueError('empty allowed memory span')

        def span(address, size):
            end = address + size
            if address % 32 or address < self.memory_base or end > self.memory_limit:
                raise ValueError('unaligned or out-of-range memory span')
            return address, end

        qk = span(self.qk_address, self.head_dim * 64)
        v = span(self.value_address, self.value_dim * 64)
        if self.last_tile:
            out = span(self.output_address, self.value_dim * 64)
            if any(out[0] < r[1] and r[0] < out[1] for r in (qk, v)):
                raise ValueError('output overlaps live input')
        if not self.fresh:
            if not isinstance(previous, TileDescriptor) or previous.last_tile:
                raise ValueError('no open successful context')
            fields = ('context_id', 'q_identity', 'head_dim', 'value_dim', 'causal',
                      'query_base', 'query_end', 'kv_length')
            if any(getattr(self, f) != getattr(previous, f) for f in fields) or self.key_base != previous.key_base + 16:
                raise ValueError('context changed or key tile skipped/replayed')
        return self
