"""Explicit serial acceptance gate; never program/reset/retry or overlap a baseline."""
import argparse
import json
import subprocess
import sys
from pathlib import Path


def check_baseline(runtime):
    if (runtime/'baseline-matrix01.exit-code.txt').read_text().strip()!='0':
        raise RuntimeError('baseline exited unsuccessfully; retain evidence, stop')
    root=runtime/'baseline-matrix01'
    if json.loads((root/'completed.json').read_text())['cases']!=6:
        raise RuntimeError('baseline matrix incomplete')
    manifest=json.loads((root/'matrix.json').read_text())
    if len(manifest['entries'])!=6:raise RuntimeError('expected six cases')
    accepted=[]
    for entry in manifest['entries']:
        out=Path(entry['out']);s=json.loads((out/'summary.json').read_text())
        if s['status']!='completed_measurement':raise RuntimeError('incomplete case')
        if not (s['native_ids']==s['teacher_forced_ids']==s['free_ids']):
            raise RuntimeError(f'token divergence requires review: {out}')
        n=entry['output_tokens'];reference=None;count=0
        with (out/'benchmark/samples.jsonl').open() as f:
            for line in f:
                r=json.loads(line);count+=1
                if r['status']!='completed':raise RuntimeError('failed baseline request')
                v=r['result']
                if reference is None:reference=v['token_ids']
                if v['token_ids']!=reference:raise RuntimeError(f'paired token divergence: {out}')
                if r['backend']=='fpga':
                    a=v['accounting']
                    if a['attention_dispatches']!=28*n or a['submitted_tiles']!=a['completed_tiles']:
                        raise RuntimeError('incomplete FPGA accounting')
                    if len(v['calls'])!=28*n:raise RuntimeError('missing per-layer traces')
                    for call in v['calls']:
                        b=call['backend']
                        if b['execution']!='xdma-sa01-unverified-image' or b['submitted_tiles']!=b['completed_tiles']:
                            raise RuntimeError('invalid FPGA trace')
        if count!=28:raise RuntimeError('expected 28 baseline samples')
        accepted.append({'model':entry['model'],'case':entry['name'],'requests':count,
                         'max_logit_abs':max(m['max_abs'] for m in s['same_context_logit_metrics'])})
    return accepted


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True)
    p.add_argument('--device',required=True);p.add_argument('--bdf',required=True);p.add_argument('--bit-sha256',required=True)
    a=p.parse_args();result=a.candidate/'candidate-acceptance01';result.mkdir(exist_ok=False)
    # All checks run before constructing a transport or submitting hardware work.
    accepted=check_baseline(a.baseline)
    (result/'baseline-gate.json').write_text(json.dumps({'scope':'completion and token consistency, not broad quality acceptance','cases':accepted},indent=2)+'\n')
    scripts=a.candidate/'examples/standard_attention'
    stages=[('attention',[sys.executable,'-u',str(scripts/'run_board_attention.py'),
         '--bitstream',str(a.candidate/'bits-experimental01/STANDARD-ATTENTION-A150-APB100_EXPERIMENTAL.bit'),
         '--confirm-loaded-bit-sha256',a.bit_sha256,'--exclusive-device-and-workspace',
         '--device',a.device,'--bdf',a.bdf,'--workspace-base','0','--mmio-module',str(a.candidate/'generators/fsa/python/fsa/xdma_mmio.py'),
         '--out',str(result/'attention')]),
        ('matrix',[sys.executable,'-u',str(scripts/'run_baseline_matrix.py'),
         '--runtime',str(a.candidate),'--out',str(a.candidate/'candidate-matrix01'),
         '--device',a.device,'--bdf',a.bdf,'--bit-sha256',a.bit_sha256]),
        ('summary',[sys.executable,str(scripts/'summarize_baseline_matrix.py'),
         '--matrix',str(a.candidate/'candidate-matrix01/matrix.json'),'--out',str(a.candidate/'candidate-matrix01-report')])]
    for stage,cmd in stages:
        print('START',stage,flush=True)
        with (result/f'{stage}.log').open('x') as log:
            r=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT)
        (result/f'{stage}.exit-code.txt').write_text(str(r.returncode)+'\n')
        if r.returncode:raise SystemExit(f'STOP {stage}: no retry/reset; preserve workspace and evidence')
        print('COMPLETE',stage,flush=True)
    (result/'completed.json').write_text(json.dumps({'status':'measurements_complete_not_optimization_acceptance'})+'\n')
if __name__=='__main__':main()
