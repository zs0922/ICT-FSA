"""Pack one query/key tile for the experimental full-row scratchpad loader.

No dtype conversion, FPGA access, model fallback or device allocation is implicit.
"""
from dataclasses import dataclass
import torch


@dataclass(frozen=True)
class PackedQK:
    payload: bytes
    query_length: int
    key_length: int
    head_dim: int

    @property
    def slices(self) -> int:
        return self.head_dim // 16

    @property
    def rows(self) -> int:
        return self.slices * 32


def pack_qk(query: torch.Tensor, key: torch.Tensor) -> PackedQK:
    """CPU FP16 Q/K [0..16 rows, d] -> [slice, Q-reversed/K, 16 features].

    Each slice occupies 32 scratchpad rows of 32 bytes: Q rows 15..0 then K
    rows 0..15. Missing query/key rows are +0. Absolute causal/padding metadata
    is separate: zero padding alone is NOT masking and must not imply validity.
    d is 16/64/128. Callers decide and account for any quantization beforehand.
    """
    for name, value in (('query', query), ('key', key)):
        if not isinstance(value, torch.Tensor):
            raise TypeError(f'{name}: expected torch Tensor')
        if value.device.type != 'cpu' or value.dtype != torch.float16 or value.ndim != 2:
            raise ValueError(f'{name}: expected CPU float16 [row, feature]')
        if value.shape[0] > 16 or value.shape[1] not in (16, 64, 128):
            raise ValueError(f'{name}: unsupported tile shape')
        if not torch.isfinite(value).all():
            raise ValueError(f'{name}: non-finite input unsupported')
        if ((value != 0) & (value.abs() < torch.finfo(torch.float16).tiny)).any():
            raise ValueError(f'{name}: subnormal input unsupported')
    if query.shape[1] != key.shape[1]:
        raise ValueError('Q and K head dimensions must match')
    dim = query.shape[1]
    q = torch.zeros((16, dim), dtype=torch.float16)
    k = torch.zeros((16, dim), dtype=torch.float16)
    q[:query.shape[0]] = query.detach()
    k[:key.shape[0]] = key.detach()
    packed = torch.stack([
        torch.cat((q.flip(0)[:, start:start + 16], k[:, start:start + 16]), dim=0)
        for start in range(0, dim, 16)
    ]).contiguous()
    return PackedQK(packed.numpy().astype('<f2', copy=False).tobytes(),
                    query.shape[0], key.shape[0], dim)
