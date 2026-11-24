"""Read-only audit of saved model logits and source provenance; never accesses FPGA."""
import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path

import torch
from summarize_baseline_matrix import summarize


def audit(result, repo, commit, input_tokens, output_tokens):
    result,repo=Path(result),Path(repo)
    provenance=json.loads((result/'provenance.json').read_text())
    revision=subprocess.check_output(['git','rev-parse','--verify',commit+'^{commit}'],cwd=repo,text=True).strip()
    for name,expected in provenance['source_hashes'].items():
        if Path(name).name!=name:raise ValueError('unexpected provenance source path')
        content=subprocess.check_output(['git','show',f'{revision}:examples/standard_attention/{name}'],cwd=repo)
        if hashlib.sha256(content).hexdigest()!=expected:raise ValueError(f'source mismatch: {name}')
    s=json.loads((result/'summary.json').read_text())
    tensors=torch.load(result/'logits.pt',weights_only=True,map_location='cpu')
    # Check all saved trajectories, including free generation, rather than only
    # trusting summary token agreement or teacher-forced error metrics.
    for trajectory in ('native','teacher_forced','free'):
        logits=tensors[trajectory];ids=s[trajectory+'_ids']
        if len(logits)!=output_tokens or len(ids)!=output_tokens:
            raise ValueError('missing trajectory steps')
        for logit,token in zip(logits,ids):
            if logit.ndim!=2 or logit.shape[0]!=1 or not torch.isfinite(logit).all():
                raise ValueError('invalid single-stream trajectory logits')
            if int(logit.argmax())!=token:
                raise ValueError('saved trajectory logits disagree with selected token')
    native,teacher=tensors['native'],tensors['teacher_forced']
    recorded=s['same_context_logit_metrics']
    if len(native)!=output_tokens or len(teacher)!=output_tokens or len(recorded)!=output_tokens:
        raise ValueError('missing saved logit steps')
    computed=[]
    for a,b,m in zip(native,teacher,recorded):
        if a.shape!=b.shape or not torch.isfinite(a).all() or not torch.isfinite(b).all():
            raise ValueError('invalid saved logits')
        if not math.isfinite(m['max_abs']) or not math.isfinite(m['mean_abs']):
            raise ValueError('nonfinite reported logit metric')
        diff=(a-b).abs()
        maximum=float(diff.max());mean=float(diff.mean())
        match=bool(torch.equal(a.argmax(-1),b.argmax(-1)))
        # Mean reduction order can differ across CPU thread counts; allow8 ULP relative.
        if abs(maximum-m['max_abs'])>1e-10 or not math.isclose(mean,m['mean_abs'],rel_tol=8*torch.finfo(diff.dtype).eps,abs_tol=0) or match!=m['argmax_match']:
            raise ValueError('saved logits disagree with reported metrics')
        computed.append(dict(max_abs=maximum,mean_abs=mean,argmax_match=match))
    metrics=summarize(dict(out=str(result),input_tokens=input_tokens,output_tokens=output_tokens))
    if metrics['status']!='completed':raise ValueError('measurement incomplete')
    return dict(scope='saved tensor/source/accounting audit; not broad model quality or physical image authentication',
                source_commit=revision,result=str(result.resolve()),
                max_logit_abs=max(x['max_abs'] for x in computed),
                source_files_checked=len(provenance['source_hashes']),
                same_context_metrics=computed,metrics=metrics)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--result',type=Path,required=True);p.add_argument('--repo',type=Path,required=True)
    p.add_argument('--commit',required=True);p.add_argument('--input-tokens',type=int,required=True)
    p.add_argument('--output-tokens',type=int,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    value=audit(a.result,a.repo,a.commit,a.input_tokens,a.output_tokens)
    with a.out.open('x') as f:json.dump(value,f,indent=2);f.write('\n')
    print('COMPLETE: saved logits, source hashes and measured accounting audited')

if __name__=='__main__':main()
