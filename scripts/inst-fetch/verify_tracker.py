#!/usr/bin/env python3
"""Check AXI dump byte enables, narrow writes and range boundaries via DPI."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[2]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--out', type=Path, required=True)
a = p.parse_args()
out = a.out.resolve()
out.mkdir(parents=True, exist_ok=False)
sources = [root/'scripts/inst-fetch/test_tracker.sv',
           root/'generators/fsa/src/main/resources/fsa/vsrc/AXI4WriteTracker.v',
           root/'generators/fsa/src/main/resources/fsa/csrc/AXI4WriteTracker.cc']
with (out/'build.log').open('w') as log:
    subprocess.run(['verilator', '--binary', '--timing', '--vpi', '-Wno-fatal',
                    '--top-module', 'test_tracker', '--Mdir', str(out/'obj'),
                    *map(str,sources)], check=True, stdout=log, stderr=subprocess.STDOUT)
with (out/'test.log').open('w') as log:
    subprocess.run([str(out/'obj/Vtest_tracker'), f'+dump-mem={out}/output.bin:0x1000:0xd'],
                   check=True, stdout=log, stderr=subprocess.STDOUT)
actual = (out/'output.bin').read_bytes()
expected = bytes.fromhex('44332211ddccbbaa0000000055')
assert actual == expected, (actual.hex(), expected.hex())
(out/'result.json').write_text(json.dumps(dict(status='passed', expected_hex=expected.hex(),
    actual_hex=actual.hex(), sources={str(s.relative_to(root)):hashlib.sha256(s.read_bytes()).hexdigest() for s in sources}),indent=2)+'\n')
print('PASS: upper-before-lower narrow writes, byte enables, bounded dump')
