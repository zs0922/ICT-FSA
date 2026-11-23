"""Independent FP64 true-exp reference for a completed MMIO RTL fixture.

Inputs are the exact quantized values supplied by the behavioral AXI memory.
This is offline numerical verification, not hardware participation or a fallback.
"""
import argparse
import json
import math
from pathlib import Path
import torch
from output_layout import unpack_output


def verify(directory):
    root = Path(directory)
    meta = json.loads((root / 'metadata.json').read_text())
    for name in ('query_rows', 'key_rows', 'head_dim', 'value_dim',
                 'query_base', 'key_base', 'query_end', 'kv_length'):
        if type(meta[name]) is not int or meta[name] < 0:
            raise ValueError(f'{name}: expected nonnegative integer')
    if type(meta['causal']) is not bool:
        raise ValueError('causal must be explicit bool')
    if (meta['query_rows'] != 16 or meta['key_rows'] != 16 or
            meta['head_dim'] not in (16,64,128) or meta['value_dim'] not in (16,64,128)):
        raise ValueError('expected one complete physical 16x16 tile')

    def load(name, rows, columns):
        data = (root/name).read_bytes()
        if len(data) != rows*columns*4:
            raise ValueError(f'{name}: incorrect FP32 byte count')
        # Capture format is IEEE little-endian; decode explicitly rather than
        # relying on the host byte order in torch.frombuffer.
        import struct
        tensor = torch.tensor(struct.unpack('<'+'f'*(rows*columns),data), dtype=torch.float64).reshape(rows,columns)
        if not torch.isfinite(tensor).all():
            raise ValueError(f'{name}: nonfinite input')
        return tensor

    q = load('q-fp32.bin',16,meta['head_dim'])
    k = load('k-fp32.bin',16,meta['head_dim'])
    v = load('v-fp32.bin',16,meta['value_dim'])
    scores = (q @ k.T) / math.sqrt(meta['head_dim'])
    qi = torch.arange(16) + meta['query_base']
    ki = torch.arange(16) + meta['key_base']
    keep = (qi[:,None] < meta['query_end']) & (ki[None,:] < meta['kv_length'])
    if meta['causal']:
        keep &= ki[None,:] <= qi[:,None]
    valid = keep.any(dim=1)
    scores = scores.masked_fill(~keep, -torch.inf)
    scores[~valid] = 0  # avoid undefined all-masked softmax; defined output is zero
    probability = torch.softmax(scores,dim=-1)
    probability[~valid] = 0
    reference = probability @ v
    actual = unpack_output((root/'attention-output.bin').read_bytes(),meta['value_dim'],completed=True).double()
    absolute = (actual-reference).abs()
    mixed = absolute/reference.abs().clamp_min(1)
    limit = 0.002  # unchanged prior true-exp mixed acceptance limit
    if not torch.isfinite(actual).all() or not torch.all(mixed <= limit):
        raise AssertionError(f'MMIO output differs from FP64 true-exp reference: max mixed {mixed.max().item():.9g}')
    result={'values':actual.numel(),'max_absolute_error':absolute.max().item(),
            'max_mixed_error':mixed.max().item(),'mixed_limit':limit,
            'reference':'FP64 matmul / sqrt(d), true-exp softmax, matmul',
            'scope':'single captured successful tile, simulated memory, no board claim'}
    print('PASS: independent MMIO attention FP64 reference '+json.dumps(result,sort_keys=True))
    return result


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    verify(parser.parse_args().directory)
