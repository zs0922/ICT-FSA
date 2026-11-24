"""Serial context-validation runner; requires completed A/B evidence, never resets or retries."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import torch


def review_case(entry):
    out=Path(entry['out']);s=json.loads((out/'summary.json').read_text())
    provenance=json.loads((out/'provenance.json').read_text())
    if s['status']!='completed_measurement':raise ValueError('incomplete model run')
    if provenance['model']!=entry['model'] or provenance['prompt']!=entry['prompt']:
        raise ValueError('workload mismatch')
    if len(s['prompt_token_ids'][0])!=entry['input_tokens']:raise ValueError('input token count mismatch')
    if s['prompt_token_ids'][0]!=entry['prompt_token_ids']:raise ValueError('input token IDs changed')
    if not s['native_ids']==s['teacher_forced_ids']==s['free_ids']:
        raise ValueError('token divergence: preserve results for numerical review; no next case')
    tensors=torch.load(out/'logits.pt',weights_only=True,map_location='cpu')
    for kind in ('native','teacher_forced','free'):
        if len(tensors[kind])!=entry['output_tokens'] or len(s[kind+'_ids'])!=entry['output_tokens']:raise ValueError('incomplete logit trajectory')
        for x,token in zip(tensors[kind],s[kind+'_ids']):
            if x.ndim!=2 or x.shape[0]!=1 or not torch.isfinite(x).all() or int(x.argmax())!=token:raise ValueError('invalid saved logits/tokens')
    errors=[]
    for a,b,m in zip(tensors['native'],tensors['teacher_forced'],s['same_context_logit_metrics']):
        if a.shape!=b.shape:raise ValueError('logit vocabulary shape mismatch')
        if not math.isfinite(m['max_abs']):raise ValueError('nonfinite reported logit metric')
        error=float((a-b).abs().max())
        if abs(error-m['max_abs'])>1e-10:raise ValueError('logit error evidence mismatch')
        errors.append(error)
    if len(errors)!=entry['output_tokens']:raise ValueError('missing logit error steps')
    calls=json.loads((out/'calls.json').read_text());budget=entry['per_trajectory_budget']
    for kind in ('teacher_forced','free'):
        a=s[kind]
        if len(calls[kind])!=budget['attention_calls'] or a['attention_dispatches']!=budget['attention_calls']:
            raise ValueError('missing model attention calls')
        for key,want in [('submitted_tiles',budget['tiles']),('completed_tiles',budget['tiles']),
                         ('uploaded_bytes',budget['upload_bytes']),('downloaded_bytes',budget['download_bytes'])]:
            if a[key]!=want or sum(c['backend'][key] for c in calls[kind])!=want:raise ValueError('traffic/count mismatch')
        if any(c['backend']['submitted_tiles']!=c['backend']['completed_tiles'] for c in calls[kind]):
            raise ValueError('incomplete individual attention dispatch')
        if any(c['backend']['execution']!='xdma-sa01-unverified-image' for c in calls[kind]):raise ValueError('non-FPGA execution')
    return dict(model=entry['model'],input_tokens=entry['input_tokens'],output_tokens=entry['output_tokens'],
                tokens_match=True,max_logit_abs=max(errors),budget=budget,
                scope='context trajectory consistency; not broad language quality or repeated performance acceptance')


def check_comparison(comparison):
    expected={(model,name):(length,outputs)
              for model,short in [('qwen3',5),('deepseek-qwen',6)]
              for name,length,outputs in [('short-out16',short,16),('in32-out8',32,8),('in128-out8',128,8)]}
    cases=comparison['cases']
    if len(cases)!=6 or {(c['model'],c['case']) for c in cases}!=set(expected):
        raise ValueError('six distinct expected A/B cases required first')
    for c in cases:
        if (c['input_tokens'],c['output_tokens'])!=expected[(c['model'],c['case'])]:
            raise ValueError('A/B workload sizes changed')
        for label in ('baseline','candidate'):
            r=c[label]
            if r['status']!='completed' or not r['free_tokens_match_native'] or r['measured_token_agreement']!={'matching_pairs':10,'complete_pairs':10}:
                raise ValueError('incomplete/divergent A/B evidence')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan',type=Path,required=True);p.add_argument('--comparison',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--dry-run',action='store_true')
    a=p.parse_args();plan=json.loads(a.plan.read_text());comparison=json.loads(a.comparison.read_text())
    check_comparison(comparison)
    entries=plan['entries']
    if len(entries)!=6 or len({e['out'] for e in entries})!=6:raise ValueError('expected six distinct output paths')
    if any(Path(e['out']).exists() for e in entries):raise ValueError('output already exists: preserve it, no retry')
    a.out.mkdir(parents=True,exist_ok=False)
    (a.out/'plan.json').write_text(json.dumps(plan,indent=2)+'\n')
    if a.dry_run:
        print('DRY RUN: comparison gate and fresh outputs checked; no device access');return
    with (a.out/'progress.jsonl').open('x') as progress:
        for index,entry in enumerate(entries):
            print('START',entry['model'],entry['input_tokens'],flush=True)
            with (a.out/f'case{index}.log').open('x') as log:
                rc=subprocess.run(entry['command'],stdout=log,stderr=subprocess.STDOUT).returncode
            (a.out/f'case{index}.exit-code.txt').write_text(str(rc)+'\n')
            if rc:raise RuntimeError('failed child: retain workspace, no retry/reset/next case')
            result=review_case(entry)
            progress.write(json.dumps(result)+'\n');progress.flush()
            print('COMPLETE',entry['model'],entry['input_tokens'],flush=True)
    (a.out/'completed.json').write_text(json.dumps({'status':'context_checks_completed','cases':6})+'\n')

if __name__=='__main__':main()
