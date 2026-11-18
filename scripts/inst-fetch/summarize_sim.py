#!/usr/bin/env python3
"""Summarize paired functional simulations, never board speedup evidence."""
import argparse
import json
import hashlib
from pathlib import Path
import re

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--build', type=Path, required=True)
p.add_argument('--out', type=Path, required=True)
p.add_argument('--require-long', action='store_true', help='Require the 16x16 seq1024 pair')
a = p.parse_args()
if a.out.exists():
    p.error('Output exists; choose a new summary path')
rows = []
for sim in sorted(a.build.glob('sim[0-9]*')):
    for ref in sorted(sim.glob('mode0-seq*/result.json')):
        seq = json.loads(ref.read_text())['seq']
        pair = [ref, sim / f'mode1-seq{seq}/result.json']
        counters = []
        records = []
        images = []
        for result in pair:
            record = json.loads(result.read_text())
            records.append(record)
            images.append(hashlib.sha256(result.with_name("inst.bin").read_bytes()).hexdigest())
            if not record['bitwise_equal']:
                raise SystemExit(f'Numerical failure: {result}')
            log = result.with_name('test.log').read_text()
            if '*** PASSED ***' not in log:
                raise SystemExit(f'Missing simulation completion: {result}')
            counters.append({k: int(v) for k, v in re.findall(r'FSA: (\w+) =\s+(\d+)', log)})
        for key in ('seed', 'seq', 'shape', 'serialize_output_store', 'repeated_tasks', 'expected_sha256'):
            if records[0].get(key) != records[1].get(key):
                raise SystemExit(f'Paired input/schedule mismatch ({key}): {sim}, seq={seq}')
        if images[0] != images[1]:
            raise SystemExit(f'Paired instruction image mismatch: {sim}, seq={seq}')
        if counters[0]['rawInst'] != counters[1]['rawInst']:
            raise SystemExit(f'Instruction count mismatch: {sim}, seq={seq}')
        rows.append(dict(array=int(sim.name[3:]), seq=seq, mmio=counters[0], fetch=counters[1]))
if a.require_long and not any(r['array'] == 16 and r['seq'] == 1024 for r in rows):
    p.error('Missing required 16x16 seq1024 pair; no summary written')
if not rows:
    p.error('No completed paired simulations')
lines = ['# Instruction-fetch simulation comparison', '',
         'ELF preloaded instructions; excludes upload. This is NOT a board speedup measurement.', '',
         '|Array|Seq|MMIO cycles|Fetch cycles|MMIO bubble|Fetch bubble|Bitwise equal|',
         '|---:|---:|---:|---:|---:|---:|---|']
for row in sorted(rows, key=lambda r: (r['array'], r['seq'])):
    m, f = row['mmio'], row['fetch']
    lines.append(f"|{row['array']}|{row['seq']}|{m['execTime']}|{f['execTime']}|{m['mxBubble']}|{f['mxBubble']}|yes|")
a.out.write_text('\n'.join(lines)+'\n')
print(a.out)
