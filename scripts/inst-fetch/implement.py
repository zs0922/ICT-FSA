#!/usr/bin/env python3
"""Fresh experimental P&R after actual functional gates; never export/program."""
import argparse
import hashlib
import json
from pathlib import Path
import os
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--build',type=Path,required=True)
p.add_argument('--vivado',type=Path,required=True)
a=p.parse_args();out=a.build.resolve();vivado=a.vivado.resolve(strict=True)
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
jar=out/'generator.jar';jsha=sha(jar)
for name in ('store','unit'):
    r=json.loads((out/name/'result.json').read_text())
    if r['status']!='passed' or r['jar_sha256']!=jsha:
        p.error(f'{name} result does not match generator')
startup=json.loads((out/'startup/generator.json').read_text())
if startup['status']!='passed' or startup['jar_sha256']!=jsha:
    p.error('Reset/startup regression does not match generator')
for mode in (0,1):
    for seq in (16,32,64,1024):
        r=json.loads((out/f'sim16/mode{mode}-seq{seq}/result.json').read_text())
        if not r['bitwise_equal'] or not r['serialize_output_store']:
            p.error('Numerical or safe schedule gate failed')
        if seq != 1024 and r.get('repeated_tasks')!=3:
            p.error('Require three consecutive tasks for each short case')
        log=(out/f'sim16/mode{mode}-seq{seq}/test.log').read_text()
        count=r.get('repeated_tasks',1)
        if f'FSA TASK COMPLETE {count}/{count}' not in log or '*** PASSED ***' not in log:
            p.error('Missing real task completion log')
board=out/'board/chipyard.fpga.nm37.NM37FPGATestHarness.EmptyNM37Config'
if (board/'obj').exists() or (out/'implementation').exists():
    p.error('Implementation attempt exists; preserve it and choose a new attempt')
name='chipyard.fpga.nm37.NM37FPGATestHarness.EmptyNM37Config'
manifest=board/(name+'.vsrcs.f')
if not manifest.is_file():p.error('Run elaborate first')
version=subprocess.check_output([str(vivado),'-version'],text=True)
if '2020.2_AR75986' not in version:p.error('Require baseline Vivado 2020.2_AR75986')
job=out/'implementation';job.mkdir()
(job/'vivado-version.txt').write_text(version)
lock=json.loads((ROOT/'fpga/baselines/nm37-a150/source-lock.json').read_text())
for name,expected in lock['shell_hashes'].items():
    src=ROOT/'fpga/fpga-shells'/name
    if sha(src)!=expected:raise RuntimeError(f'Shell changed: {src}')
    dst=out/'shell'/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
helpers=job/'scripts';helpers.mkdir()
for src in (ROOT/'scripts/nm37-a150').glob('*.tcl'):shutil.copy2(src,helpers/src.name)
inputs={str(f.relative_to(board)):sha(f) for f in board.rglob('*') if f.is_file()}
rtl_inputs={str(Path(line).resolve(strict=True)):sha(Path(line)) for line in manifest.read_text().splitlines() if line.strip()}
(job/'inputs.json').write_text(json.dumps(dict(generator_sha256=jsha,source_commit=(out/'source-commit.txt').read_text().strip(),board_inputs=inputs,rtl_inputs=rtl_inputs,implementation_helpers={f.name:sha(f) for f in helpers.glob('*.tcl')},driver_sha256=sha(Path(__file__)),implementation_source_commit=subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip(),implementation_source_status=subprocess.check_output(["git","-C",str(ROOT),"status","--porcelain","--untracked-files=no"],text=True)),indent=2)+'\n')
env=dict(os.environ,A150_OUT=str(out))
cmd=[str(vivado),'-mode','batch','-source',str(helpers/'implement.tcl'),'-tclargs',
    '-top-module','NM37FPGATestHarness','-F',str(manifest),'-board','nm37',
    '-ip-vivado-tcls',' '.join(map(str,sorted(board.rglob('*.vivado.tcl'))))]
(job/'command.json').write_text(json.dumps(cmd,indent=2)+'\n')
with (job/'vivado.log').open('x') as log:
    rc=subprocess.run(cmd,cwd=board,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
(job/'exit-code.txt').write_text(str(rc)+'\n')
if rc:raise SystemExit(f'P&R failed ({rc}); preserve {job}/vivado.log and routed reports')
print('COMPLETE: P&R timing checks only; review new CDC/constraints and resources. No bit exported/programmed.')
