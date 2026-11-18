#!/usr/bin/env python3
"""Compile and simulate store completion unit from a freshly built generator JAR."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

root=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--jar',type=Path,required=True)
p.add_argument('--scalac',type=Path,required=True)
p.add_argument('--plugin',type=Path,required=True)
p.add_argument('--out',type=Path,required=True)
a=p.parse_args()
a.jar=a.jar.resolve(strict=True);a.scalac=a.scalac.resolve(strict=True);a.plugin=a.plugin.resolve(strict=True)
a.out=a.out.resolve();a.out.mkdir(parents=True,exist_ok=False)
classes=a.out/'classes';classes.mkdir()
def run(cmd,name):
    with (a.out/name).open('w') as log: subprocess.run(list(map(str,cmd)),check=True,stdout=log,stderr=subprocess.STDOUT,cwd=root)
run(['java','-cp',str(a.jar)+os.pathsep+str(a.scalac),'scala.tools.nsc.Main','-usejavacp','-Xplugin:'+str(a.plugin),'-d',classes,root/'scripts/inst-fetch/EmitStore.scala'],'compile.log')
run(['java','-cp',str(classes)+os.pathsep+str(a.jar),'fsa.dma.EmitStore','--target-dir',a.out/'rtl'],'emit.log')
run(['verilator','--assert','--cc','--exe','--build','-j','4','-Wno-fatal','--top-module','StoreTest','--Mdir',a.out/'obj',a.out/'rtl/StoreTest.sv',root/'scripts/inst-fetch/test_store.cpp'],'verilator.log')
run([a.out/'obj/VStoreTest'],'test.log')
h=hashlib.sha256()
with a.jar.open('rb') as f:
    for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
(a.out/'result.json').write_text(json.dumps(dict(status='passed',jar=str(a.jar),jar_sha256=h.hexdigest(),result=(a.out/'test.log').read_text()),indent=2)+'\n')
print((a.out/'test.log').read_text())
