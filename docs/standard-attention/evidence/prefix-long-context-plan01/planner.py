import json,sys,hashlib
from pathlib import Path
sys.path.insert(0,'examples/standard_attention')
from compare_prefix_model import prefix_budget
from plan_context_extension import REVISIONS,budget
from run_context_extension import review_case
root=Path('docs/standard-attention/evidence')
prior=json.loads((root/'prefix-model-plan01/plan.json').read_text())
runtime=Path('/home/zhangsi/ICT-FSA/standard-attention-runtime-cb5c4d3f')
entries=[];reviews=[]; hashes={}
for model,(_,heads) in REVISIONS.items():
 for n in (256,512,1024):
  old=Path('/tmp/fsa-context-results01')/f'{model}-in{n}-out4'
  p=json.loads((old/'provenance.json').read_text());s=json.loads((old/'summary.json').read_text())
  assert p['model']==model and p['revision']==REVISIONS[model][0]
  e=dict(out=str(old),model=model,prompt=p['prompt'],input_tokens=n,output_tokens=4,prompt_token_ids=s['prompt_token_ids'][0],per_trajectory_budget=budget(n,4,heads))
  reviews.append(review_case(e))
  for name in ('provenance.json','summary.json','calls.json','logits.pt'):
   hashes[str(old/name)]=hashlib.sha256((old/name).read_bytes()).hexdigest()
  for mode in ('full','prefix'):
   template=next(x for x in prior['entries'] if x['model']==model and x['mode']==mode)
   cmd=list(template['command']);out=runtime/'context-prefix-pairs01'/f'{model}-in{n}-out4-{mode}'
   cmd[cmd.index('--out')+1]=str(out);cmd[cmd.index('--prompt')+1]=p['prompt']
   assert cmd[cmd.index('--new-tokens')+1]=='4'
   assert ('--causal-prefix' in cmd)==(mode=='prefix')
   entries.append(dict(e,out=str(out),mode=mode,command=cmd,per_trajectory_budget=(prefix_budget if mode=='prefix' else budget)(n,4,heads)))
assert len(entries)==12 and len({e['out'] for e in entries})==12
out=root/'prefix-long-context-plan01';out.mkdir(exist_ok=False)
(out/'plan.json').write_text(json.dumps(dict(status='planned_not_executed',source_commit=prior['source_commit'],entries=entries,prerequisites='Finish and independently review current benchmark suite; verify source hashes and exclusive idle device; serial execution, stop on failure, no reset or retry',scope='same-source paired long-context numerical trajectories; not repeated performance'),indent=2)+'\n')
(out/'prior-reviews.json').write_text(json.dumps(dict(reviews=reviews,sha256=hashes),indent=2)+'\n')
(out/'planner.py').write_text(Path(__file__).read_text())
(out/'SHA256SUMS').write_text(''.join(hashlib.sha256((out/n).read_bytes()).hexdigest()+'  '+n+'\n' for n in ('plan.json','prior-reviews.json','planner.py')))
for e in entries:print(e['model'],e['input_tokens'],e['mode'],e['per_trajectory_budget']['tiles'])
