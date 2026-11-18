#!/usr/bin/env python3
"""Reject missing/empty/stale-path assembly outputs before reporting build success."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--jar',type=Path,required=True)
p.add_argument('--report',type=Path,required=True)
a=p.parse_args()
if not a.jar.is_file() or not a.jar.stat().st_size:
    p.error(f'Missing/empty generator JAR: {a.jar}; preserve attempt and rebuild in a new output')
with zipfile.ZipFile(a.jar) as z:
    for name in ('fsa/AXI4FSA.class','fsa/frontend/InstructionFetch.class',
                 'fsa/csrc/fsa_tsi.cc','fsa/vsrc/AXI4WriteTracker.v'):
        if name not in z.namelist(): p.error(f'Missing JAR entry: {name}')
    bad=z.testzip()
    if bad: p.error(f'JAR CRC failure: {bad}')
h=hashlib.sha256()
with a.jar.open('rb') as f:
    for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
with a.report.open('x') as f:
    json.dump(dict(status='jar_integrity_passed',jar=str(a.jar.resolve()),
                   bytes=a.jar.stat().st_size,sha256=h.hexdigest()),f,indent=2)
print('PASS: nonempty generator JAR, required classes/resources and ZIP CRC')
