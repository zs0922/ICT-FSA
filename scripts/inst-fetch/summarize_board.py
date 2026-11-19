#!/usr/bin/env python3
"""Summarize paired runs on the same IFETCH image; separate cold/warm calls."""
import argparse
import csv
import json
import statistics
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--mmio', type=Path, required=True)
p.add_argument('--fetch', type=Path, required=True)
p.add_argument('--out', type=Path, required=True)
a = p.parse_args()
data = {}
identities = {}
for mode, directory in (('mmio', a.mmio), ('fetch', a.fetch)):
    identities[mode] = json.loads((directory/'identity.json').read_text())
    records = json.loads((directory/'summary.json').read_text())
    rows = {}
    for r in records:
        key = (r['seq'], r['trial'])
        if key in rows or not r['bitwise_equal'] or r['fallback_calls'] != 0 or r['fpga']['status'] != 'completed':
            p.error(f'Invalid/incomplete numerical result: {mode} {key}')
        if (mode == 'mmio' and r['fpga']['submission_mode'] != 'mmio') or (mode == 'fetch' and r['fpga']['submission_mode'] != 'board-memory-fetch'):
            p.error('Unexpected transport')
        rows[key] = r
    data[mode] = rows
for key in ('device', 'bdf', 'operator_loaded_sha256'):
    if identities['mmio'][key] != identities['fetch'][key]:
        p.error(f'Identity mismatch: {key}')
for mode in data:
    if identities[mode]['export']['clock_mhz'] != 150:
        p.error('Expected 150 MHz image')
if data['mmio'].keys() != data['fetch'].keys():
    p.error('Case sets differ')
for key in data['mmio']:
    if data['mmio'][key]['seed'] != data['fetch'][key]['seed']:
        p.error('Input seeds differ')
a.out.mkdir(parents=True, exist_ok=False)
rows = []
for seq in sorted({key[0] for key in data['mmio']}):
    row = {'seq': seq}
    for mode in ('mmio', 'fetch'):
        cases = [r for (n, _), r in data[mode].items() if n == seq]
        warm = [r['fpga'] for r in cases if r['trial'] > 0]
        cold = [r['fpga'] for r in cases if r['trial'] == 0]
        if len(warm) < 2 or len(cold) != 1 or not all(r['cache_hit'] for r in warm):
            p.error('Need cold trial0 and at least two cache-hit trials')
        row[mode+'_warm_samples'] = len(warm)
        row[mode+'_hardware_ms'] = statistics.median(r['counters']['execTime']/150000 for r in warm)
        row[mode+'_bubble_pct'] = statistics.median(100*r['counters']['mxBubble']/r['counters']['execTime'] for r in warm)
        row[mode+'_backend_ms'] = statistics.median(r['backend_s']*1000 for r in warm)
        row[mode+'_cold_backend_ms'] = cold[0]['backend_s']*1000
        for metric in ('engine_total_s', 'input_dma_s', 'instruction_upload_s', 'output_dma_s'):
            row[mode+'_'+metric.replace('_s', '_ms')] = statistics.median(r['timings'][metric]*1000 for r in warm)
    for metric in ('hardware_ms', 'engine_total_ms', 'backend_ms'):
        row[metric+'_speedup'] = row['mmio_'+metric]/row['fetch_'+metric]
    rows.append(row)
with (a.out/'comparison.csv').open('w') as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
lines = ['# Same-bit MMIO vs instruction fetch board results', '',
         '150 MHz; identical safe store-fence scheduling and seed sets. All outputs bitwise equal to PyEasyFloat; no fallback.',
         'Warm values are medians of trials 1 onward (plan-cache hits); trial 0 is retained separately in CSV. These are backend calls, not full-model inference.', '',
         '|seq|MMIO hardware ms|Fetch hardware ms|HW speedup|MMIO backend ms|Fetch backend ms|Backend speedup|MMIO bubble %|Fetch bubble %|',
         '|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for r in rows:
    lines.append('|'+str(r['seq'])+'|'+'|'.join(f'{r[k]:.4f}' for k in ('mmio_hardware_ms','fetch_hardware_ms','hardware_ms_speedup','mmio_backend_ms','fetch_backend_ms','backend_ms_speedup','mmio_bubble_pct','fetch_bubble_pct'))+'|')
lines += ['', 'Hardware timing excludes host upload. Backend timing includes plan lookup/binding, validation, tensor and instruction transfer, completion, and output readback; reference computation is outside timing.',
          'Bubble/active/diagnostic counters can overlap and must not be summed as mutually exclusive cycle categories.',
          'Only a few sequential samples were taken; not a randomized or steady-state statistical benchmark. File hashes and operator confirmation are not an on-chip build ID.', '']
(a.out/'comparison.md').write_text('\n'.join(lines))
print('\n'.join(lines))
