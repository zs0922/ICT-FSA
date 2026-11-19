#!/usr/bin/env python3
"""Emit the production reset/startup harness from the candidate JAR and test it."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[2]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--jar', type=Path, required=True)
p.add_argument('--scalac', type=Path, required=True)
p.add_argument('--plugin', type=Path, required=True)
p.add_argument('--out', type=Path, required=True)
a = p.parse_args()
a.jar = a.jar.resolve(strict=True)
a.out = a.out.resolve()
a.out.mkdir(parents=True, exist_ok=False)
classes = a.out / 'classes'
classes.mkdir()

def run(cmd, name):
    with (a.out / name).open('x') as log:
        subprocess.run(list(map(str, cmd)), cwd=root, stdout=log,
                       stderr=subprocess.STDOUT, check=True)

run(['java', '-cp', str(a.jar)+':'+str(a.scalac.resolve(strict=True)),
     'scala.tools.nsc.Main', '-usejavacp', '-Xplugin:'+str(a.plugin.resolve(strict=True)),
     '-d', classes, root/'fpga/src/test/scala/chipyard/fpga/u280/HBMStartupVerification.scala'], 'compile.log')
run(['java', '-cp', str(classes)+':'+str(a.jar),
     'chipyard.fpga.u280.HBMStartupVerification', a.out/'rtl'], 'emit.log')
run([sys.executable, root/'scripts/nm37-a150/verify_hbm_startup.py',
     '--rtl', a.out/'rtl', '--out', a.out], 'verify.log')
h = hashlib.sha256()
with a.jar.open('rb') as f:
    for chunk in iter(lambda: f.read(1024*1024), b''):
        h.update(chunk)
(a.out/'generator.json').write_text(json.dumps({'jar_sha256': h.hexdigest(),
                                               'status': 'passed'}, indent=2)+'\n')
print('PASS: candidate JAR reset/startup regression')
