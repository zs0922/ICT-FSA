#!/usr/bin/env python3
"""Fail-closed MET1 experimental export. No hardware access, programming or push."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
BIT_NAME = 'STANDARD-ATTENTION-A150-APB100-MET1_EXPERIMENTAL.bit'


def sha256(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def verify_inputs(implementation, expected_manifest_hash=None):
    manifest=implementation/'inputs.json'
    manifest_hash=sha256(manifest)
    if expected_manifest_hash is not None and manifest_hash != expected_manifest_hash:
        raise RuntimeError('implementation inputs.json changed during export')
    entries=json.loads(manifest.read_text())
    if not isinstance(entries,dict) or not entries:
        raise RuntimeError('empty/malformed frozen input manifest')
    for name, expected in entries.items():
        rel=Path(name)
        if rel.is_absolute() or '..' in rel.parts or not re.fullmatch('[0-9a-f]{64}',str(expected)):
            raise RuntimeError(f'invalid frozen input entry: {name}')
        path=implementation/rel
        if not path.is_file() or sha256(path) != expected:
            raise RuntimeError(f'frozen input changed/missing: {name}')
    return manifest_hash, len(entries)


def wait_for_implementation(implementation, seconds):
    deadline=time.monotonic()+seconds
    stamp=implementation/'exit-code.txt'
    while not stamp.is_file():
        remaining=deadline-time.monotonic()
        if remaining <= 0:
            raise RuntimeError('implementation has no exit-code.txt; still running or incomplete')
        time.sleep(min(5,remaining))
    if stamp.read_text().strip() != '0':
        raise RuntimeError('implementation failed: exit-code.txt is not 0; no export attempted')


def git_commit(value):
    if not re.fullmatch('[0-9a-f]{40}',value):
        raise ValueError('source commits must be explicit full 40-character lowercase hashes')
    result=subprocess.run(['git','-C',str(ROOT),'rev-parse','--verify',value+'^{commit}'],
                          check=True,capture_output=True,text=True)
    if result.stdout.strip()!=value:
        raise RuntimeError('commit object mismatch')
    return value


def export(args):
    for name in ('implementation','out'):
        if not getattr(args,name).is_absolute():
            raise ValueError(f'--{name} must be an absolute path')
    implementation=args.implementation.resolve(strict=True)
    out=args.out
    if not math.isfinite(args.wait_seconds) or not 0<=args.wait_seconds<=86400:
        raise ValueError('--wait-seconds must be finite and in [0,86400]')
    out.mkdir(parents=True,exist_ok=False)
    out=out.resolve()
    try:
        driver_commit=git_commit(args.source_commit)
        hardware_commit=git_commit(args.hardware_source_commit)
        export_commit=subprocess.run(['git','-C',str(ROOT),'rev-parse','HEAD'],
                                     check=True,capture_output=True,text=True).stdout.strip()
        base=(ROOT/'scripts/ict/export.tcl').read_text()
        marker='write_bitstream $bit'
        if base.count(marker)!=1:
            raise RuntimeError('export.tcl changed: expected one write_bitstream insertion point')
        audit=(ROOT/'prototypes/standard_attention/audit_reset_domains.tcl').read_bytes()
        (out/'audit_reset_domains.tcl').write_bytes(audit)
        (out/'export-original.tcl').write_text(base)
        # Existing reports/update_timing activate checkpoint clocks before read-only audit.
        base=base.replace(marker,
            'source [file join [file dirname [info script]] audit_reset_domains.tcl]\n'+marker)
        script=out/'export.tcl';script.write_text(base)
        tool_copy=out/'export_met1_experiment.frozen.py'
        tool_copy.write_bytes(Path(__file__).read_bytes())
        frozen={name:sha256(out/name) for name in
                ('export-original.tcl','export.tcl','audit_reset_domains.tcl',tool_copy.name)}
        executable=shutil.which(args.vivado)
        if executable is None:
            raise RuntimeError('Vivado executable not found/executable')
        vivado=str(Path(executable).resolve(strict=True))
        launch=dict(implementation=str(implementation),out=str(out),wait_seconds=args.wait_seconds,
                    implementation_driver_commit=driver_commit,hardware_source_commit=hardware_commit,
                    export_tool_commit=export_commit,frozen_files=frozen,vivado=vivado)
        (out/'launch.json').write_text(json.dumps(launch,indent=2)+'\n')
        version=subprocess.run([vivado,'-version'],check=True,capture_output=True,text=True,timeout=60)
        (out/'vivado-version.txt').write_text(version.stdout+version.stderr)
        wait_for_implementation(implementation,args.wait_seconds)
        inputs_hash,input_count=verify_inputs(implementation)
        for name,expected in frozen.items():
            if sha256(out/name)!=expected:
                raise RuntimeError(f'frozen export script changed while waiting: {name}')
        dcp=implementation/'design/obj/post_route.dcp'
        if not dcp.is_file() or dcp.stat().st_size==0:
            raise RuntimeError('missing/empty routed checkpoint')
        dcp_hash=sha256(dcp)
        bit=out/BIT_NAME
        command=[vivado,'-mode','batch','-source',str(script),'-tclargs',
                 str(dcp),str(out),'150',str(bit)]
        (out/'command.json').write_text(json.dumps(command,indent=2)+'\n')
        with (out/'vivado-export.log').open('x') as log:
            result=subprocess.run(command,cwd=out,stdout=log,stderr=subprocess.STDOUT)
        (out/'vivado-exit-code.txt').write_text(str(result.returncode)+'\n')
        if result.returncode != 0:
            raise RuntimeError(f'Vivado export/gate failed: exit={result.returncode}; inspect vivado-export.log')
        if not bit.is_file() or bit.stat().st_size==0:
            raise RuntimeError('Vivado returned success without a nonempty bitstream')
        if sha256(dcp)!=dcp_hash:
            raise RuntimeError('routed checkpoint changed during export')
        verify_inputs(implementation,inputs_hash)
        if (implementation/'exit-code.txt').read_text().strip()!='0':
            raise RuntimeError('implementation exit status changed during export')
        for name,expected in frozen.items():
            if sha256(out/name)!=expected:
                raise RuntimeError(f'export audit/script changed: {name}')
        manifest=dict(schema='ict-fsa.met1-experimental-export',schema_version=1,
            status='exported',purpose='EXPERIMENTAL_BOARD_TEST',release_approved=False,
            cdc_review='not_closed_by_export',clock_mhz=150,
            bitstream=dict(path=bit.name,sha256=sha256(bit),size_bytes=bit.stat().st_size),
            implementation=dict(path=str(implementation),inputs_sha256=inputs_hash,
                                frozen_input_count=input_count),
            dcp=dict(path=str(dcp),sha256=dcp_hash),scripts=frozen,
            source=dict(implementation_driver_commit=driver_commit,
                        hardware_source_commit=hardware_commit,export_tool_commit=export_commit,
                        export_tool_sha256=frozen[tool_copy.name],
                        caller_provenance='Explicit caller-supplied commits verified as git objects; '
                         'not inferred from current HEAD or authenticated against elaboration inputs.'),
            validation='Frozen inputs, unchanged DCP, existing strict 150MHz setup/hold/pulse/DRC '
                       'guards and independent reset-domain/ASYNC_REG audit; not board/numerical acceptance')
        # Publish success manifest only after every guard, via atomic same-directory rename.
        pending=out/'experiment.json.pending'
        pending.write_text(json.dumps(manifest,indent=2,allow_nan=False)+'\n')
        checksum_names=[BIT_NAME,*frozen,'launch.json','vivado-version.txt','command.json']
        sums=[f'{sha256(out/name)}  {name}' for name in checksum_names]
        sums.append(f'{sha256(pending)}  experiment.json')
        (out/'SHA256SUMS').write_text('\n'.join(sums)+'\n')
        (out/'exit-code.txt').write_text('0\n')
        pending.rename(out/'experiment.json')
        return manifest
    except BaseException:
        (out/'error.log').write_text(traceback.format_exc())
        (out/'exit-code.txt').write_text('1\n')
        raise


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--implementation',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--source-commit',required=True,help='Frozen implementation DRIVER full commit, not assumed RTL baseline')
    p.add_argument('--hardware-source-commit',required=True,help='Explicit elaborated RTL source full commit')
    p.add_argument('--wait-seconds',type=float,default=0)
    p.add_argument('--vivado',default=os.environ.get('FSA_VIVADO','/opt/Xilinx_2020.2/Vivado/2020.2/bin/vivado'))
    a=p.parse_args()
    try:
        manifest=export(a)
    except Exception as exc:
        print(f'ERROR: {exc}',file=sys.stderr)
        return 1
    print(json.dumps(manifest,indent=2))
    return 0

if __name__=='__main__':
    sys.exit(main())
