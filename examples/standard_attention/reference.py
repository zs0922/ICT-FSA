"""Explicit CPU semantic oracle. This module never executes FPGA work."""
import math
import torch


def attention(q, k, v, *, causal=True, query_start=0, valid_kv=None, scale=None):
    """BHLD tensors; absolute query positions and prefix KV lengths per batch.

    GQA maps contiguous groups of Q heads to each KV head. Masked rows
    return zero. Result is FP32; callers must explicitly choose conversion.
    This is a correctness oracle, not the FSA arithmetic reference or fallback.
    """
    if any(x.ndim != 4 or not x.is_floating_point() for x in (q, k, v)):
        raise ValueError('Expected floating BHLD tensors')
    b, h, l, d = q.shape
    if min(q.shape) <= 0 or min(k.shape) <= 0:
        raise ValueError('Empty dimensions are unsupported')
    if k.shape != v.shape or k.shape[0] != b or k.shape[-1] != d or h % k.shape[1]:
        raise ValueError('Incompatible Q/K/V or GQA head counts')
    if any(x.device.type != 'cpu' for x in (q, k, v)):
        raise ValueError('Oracle requires CPU tensors')
    if any(not torch.isfinite(x).all() for x in (q, k, v)):
        raise ValueError('Non-finite input')
    if type(query_start) is not int or query_start < 0:
        raise ValueError('query_start must be a nonnegative absolute position')
    n = k.shape[2]
    if causal and query_start + l > n:
        raise ValueError('Query positions exceed KV extent')
    lengths = [n] * b if valid_kv is None else list(valid_kv)
    if len(lengths) != b or any(type(x) is not int or not 0 <= x <= n for x in lengths):
        raise ValueError('Invalid prefix KV lengths')
    factor = 1 / math.sqrt(d) if scale is None else scale
    if not math.isfinite(factor):
        raise ValueError('Scale must be finite')
    kk = k.float().repeat_interleave(h // k.shape[1], dim=1)
    vv = v.float().repeat_interleave(h // k.shape[1], dim=1)
    scores = q.float() @ kk.transpose(-1, -2) * factor
    keys = torch.arange(n)
    keep = (keys[None, :] < torch.tensor(lengths)[:, None])[:, None, None, :]
    if causal:
        keep = keep & (keys[None, :] <= query_start + torch.arange(l)[:, None])[None, None]
    scores = scores.masked_fill(~keep, -torch.inf)
    nonempty = keep.any(-1, keepdim=True)
    probabilities = torch.softmax(torch.where(nonempty, scores, 0.0), dim=-1)
    probabilities = probabilities.masked_fill(~keep, 0.0)
    return probabilities @ vv


def require_current_fpga_support(q, k, v, *, causal=True):
    """Preflight only: no device open and no silent CPU substitution."""
    if causal:
        raise NotImplementedError('Current IFETCH bitstream has no verified causal mask')
    if any(x.ndim != 4 for x in (q, k, v)):
        raise ValueError('Expected BHLD tensors')
    if any(x.shape[-1] != 16 for x in (q, k, v)):
        raise NotImplementedError('Current FPGA backend supports only head_dim=16')
    if any(x.shape[2] < 16 or x.shape[2] > 1024 or x.shape[2] % 16 for x in (q, k, v)):
        raise NotImplementedError('Current FPGA backend requires aligned lengths 16..1024')
    raise NotImplementedError('Standard multihead FPGA adapter is not implemented yet')
