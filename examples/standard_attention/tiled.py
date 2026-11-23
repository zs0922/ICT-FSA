"""Executable block-level specification, CPU only, not cycle/bit accurate RTL."""
import math
import torch


def tiled_attention(q, k, v, *, causal=True, query_start=0, valid_kv=None, tile=16):
    if type(tile) is not int or tile <= 0:
        raise ValueError('tile must be positive')
    if any(x.ndim != 4 or x.device.type != 'cpu' or not x.is_floating_point()
           or not torch.isfinite(x).all() for x in (q,k,v)):
        raise ValueError('Expected finite floating CPU BHLD tensors')
    b,h,l,d = q.shape
    if min(q.shape) <= 0 or min(k.shape) <= 0 or k.shape != v.shape or k.shape[0] != b or k.shape[-1] != d or h % k.shape[1]:
        raise ValueError('Incompatible shapes')
    n = k.shape[2]
    if type(query_start) is not int or query_start < 0 or (causal and query_start+l > n):
        raise ValueError('Invalid absolute query positions')
    lengths = [n]*b if valid_kv is None else list(valid_kv)
    if len(lengths) != b or any(type(x) is not int or not 0 <= x <= n for x in lengths):
        raise ValueError('Invalid KV lengths')
    out = torch.zeros(b,h,l,d)
    trace = dict(score_slices=0, score_finalizes=0, skipped_tiles=0,
                 value_slices=0, max_score_elements=0, fpga_calls=0,
                 execution='cpu-block-specification')
    for batch in range(b):
        for head in range(h):
            kvhead = head // (h // k.shape[1])
            for qi in range(0,l,tile):
                qn = min(tile,l-qi)
                maximum = torch.full((qn,), -torch.inf)
                denominator = torch.zeros(qn)
                numerator = torch.zeros(qn,d)
                for ki in range(0,n,tile):
                    kn = min(tile,n-ki)
                    visible = (ki+torch.arange(kn))[None,:] < lengths[batch]
                    visible = visible.expand(qn,kn)
                    if causal:
                        visible = visible & ((ki+torch.arange(kn))[None,:] <=
                            (query_start+qi+torch.arange(qn))[:,None])
                    if not visible.any():
                        trace['skipped_tiles'] += 1
                        continue
                    score = torch.zeros(qn,kn)
                    for di in range(0,d,tile):
                        # All dimension slices contribute before ANY max/exp.
                        score += q[batch,head,qi:qi+qn,di:di+tile].float() @ k[batch,kvhead,ki:ki+kn,di:di+tile].float().T
                        trace['score_slices'] += 1
                    score *= 1/math.sqrt(d)
                    score.masked_fill_(~visible,-torch.inf)
                    trace['score_finalizes'] += 1
                    trace['max_score_elements'] = max(trace['max_score_elements'],score.numel())
                    new_maximum = torch.maximum(maximum,score.max(-1).values)
                    has_old = denominator > 0
                    has_new = visible.any(-1)
                    # Empty history/tile must never evaluate inf-inf in exp.
                    safe_max = torch.where(torch.isfinite(new_maximum),new_maximum,0)
                    alpha = torch.exp(torch.where(has_old,maximum-safe_max,0)) * has_old
                    delta = torch.where(visible,score-safe_max[:,None],0)
                    probabilities = torch.exp(delta)*visible
                    denominator = alpha*denominator + probabilities.sum(-1)
                    for di in range(0,d,tile):
                        numerator[:,di:di+tile] = alpha[:,None]*numerator[:,di:di+tile] + probabilities @ v[batch,kvhead,ki:ki+kn,di:di+tile].float()
                        trace['value_slices'] += 1
                    maximum = torch.where(has_old | has_new,new_maximum,maximum)
                out[batch,head,qi:qi+qn] = numerator / denominator.clamp_min(torch.finfo(torch.float32).tiny)[:,None]
    return out,trace
