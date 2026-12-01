#!/usr/bin/env python3
"""Recompute SA01 host costs and hypothetical payload bounds; no board access.

Measured times come from the archived native-matrix review. Transaction counts
are reconstructed from its accepted prefix schedule, not re-read from raw logs.
Payload bounds describe a proposed resident-KV interface, not achieved speedup.
"""
import argparse
import hashlib
import json
from pathlib import Path


def analyze(root):
    source = root / 'docs/standard-attention/evidence/native-matrix01/review.json'
    review = json.loads(source.read_text())
    matches = [r for r in review['rows'] if r['input_tokens'] == 128
               and r['output_tokens'] == 128 and r['submit_mode'] == 'native'
               and r['backend'] == 'FPGA+CPU']
    if len(matches) != 1:
        raise ValueError('expected one accepted native 128/128 row')
    row = matches[0]
    t = row['stages_mean_s']
    layers, heads, d = 16, 32, 64
    qblocks = (row['input_tokens'] + 15) // 16
    tiles = layers * heads * (qblocks * (qblocks + 1) // 2
                             + sum((128 + step + 15) // 16 for step in range(1, 128)))
    outputs = layers * heads * (qblocks + 127)
    uploaded = tiles * 128 * d
    downloaded = outputs * 64 * d
    parts = {k: t[k] for k in ('prepare_seconds', 'upload_seconds',
             'control_submit_seconds', 'control_wait_seconds', 'download_seconds',
             'head_other_seconds', 'outside_heads_seconds')}
    total = row['request_mean_s']
    assert abs(sum(parts.values()) - total) < 1e-6
    assert tiles == 829440 and uploaded == 6794772480 and downloaded == 283115520
    gqa_heads, kv_length = 8, 1024
    current = heads * (((kv_length + 15) // 16) * 64 * (d + d) + 64 * d)
    resident = 2 * heads * d + gqa_heads * (2 * d + 4 * d) + 4 * heads * d
    assert current == 16908288 and resident == 15360
    return {
        'evidence': {'review': str(source.relative_to(root)),
                     'sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                     'source_commit': review['source'],
                     'kind': 'archived measured time; schedule-derived counts; hypothetical bounds'},
        'native_llama_128_in_128_out': {
            'request_mean_s': total, 'request_p50_s': row['request_p50_s'],
            'stages_mean_s': parts,
            'stages_percent': {k: 100 * v / total for k, v in parts.items()},
            'reconstructed_tiles': tiles, 'reconstructed_upload_bytes': uploaded,
            'reconstructed_download_bytes': downloaded,
            'pwrite_calls': 2 * tiles, 'pread_calls': outputs,
            'submit_mmio_api_operations_excluding_wait_ack': 56 * tiles,
            'upload_payload_MB_per_s_during_calls': uploaded / t['upload_seconds'] / 1e6,
            'download_payload_MB_per_s_during_calls': downloaded / t['download_seconds'] / 1e6,
            'ideal_speedup_remove_submit_only_others_fixed': total / (total - t['control_submit_seconds']),
        },
        'hypothetical_resident_decode_layer': {
            'q_heads': heads, 'kv_heads': gqa_heads, 'd': d, 'dv': d,
            'kv_tokens_including_current': kv_length,
            'current_host_payload_bytes': current,
            'proposed_compact_incremental_host_payload_bytes': resident,
            'payload_reduction_factor_not_speedup': current / resident,
            'kv_capacity_bytes_all_16_layers': {
                str(n): layers * gqa_heads * n * (2 * d + 4 * d) for n in (1024, 4096, 8192)},
            'assumptions': ['previous KV already resident; initialization excluded only from steady-step bound',
                            'compact Q/O; new K/V uploaded once per KV head',
                            'FP16 Q/K and FP32 V/O, no extra history copy/readback',
                            'HBM still reads historical KV; model CPU work and metadata excluded',
                            'not a measured latency or model speedup'],
        },
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path)
    args = p.parse_args()
    text = json.dumps(analyze(Path(__file__).resolve().parents[2]), indent=2) + '\n'
    if args.out:
        # Avoid replacing an earlier research result by accident.
        with args.out.open('x') as f:
            f.write(text)
    else:
        print(text, end='')


if __name__ == '__main__':
    main()
