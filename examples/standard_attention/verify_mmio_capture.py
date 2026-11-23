"""Compare RTL accepted descriptor snapshot with an independent Python packer.

The captured descriptor comes from an isolated MMIO simulation, not a board.
"""
import argparse
from pathlib import Path
from dataclasses import replace
from mmio import pack_descriptor
from test_mmio import fixture

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('capture',type=Path)
a=p.parse_args()
actual=a.capture.read_bytes()
expected=pack_descriptor(replace(fixture(), job_id=73, context_id=91))
if actual != expected:
    raise SystemExit('FAIL: RTL descriptor snapshot differs from host ABI packing')
print('PASS: RTL accepted descriptor matches Python SA01 packing, 26 little-endian words')
