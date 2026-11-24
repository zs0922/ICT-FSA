from pathlib import Path
import gzip,hashlib,json,sys
sys.path.insert(0,'examples/standard_attention')
from plan_context_extension import REVISIONS,budget
from compare_prefix_model import prefix_budget
root=Path('docs/standard-attention/evidence')
templates=json.loads((root/'prefix-model-plan01/plan.json').read_text())
inputs=json.loads(Path('examples/standard_attention/prompt_diversity.json').read_text())
assert inputs['new_tokens']==8 and len(inputs['prompts'])==4
runtime=Path('/home/zhangsi/ICT-FSA/standard-attention-runtime-cb5c4d3f')
entries=[];prior_hashes={}
for model in REVISIONS:
 for prompt in inputs['prompts']:
  ids=None
  for mode in ('full','prefix'):
   name=f"{model}-{prompt['name']}-{mode}"
   summary=root/'prompt-prefix-software01'/name/'summary.json.gz'
   raw=gzip.decompress(summary.read_bytes());prior_hashes[str(summary)]=hashlib.sha256(raw).hexdigest()
   s=json.loads(raw)
   assert s['fpga_calls']==0 and s['prompt']==prompt['text'] and s['new_tokens']==8
   assert s['revision']==REVISIONS[model][0]
   assert s['native_token_ids']==s['emulated_teacher_forced_argmax']==s['emulated_free_token_ids']
   if ids is None:ids=s['prompt_token_ids'][0]
   assert ids==s['prompt_token_ids'][0]
   template=next(e for e in templates['entries'] if e['model']==model and e['mode']==mode)
   cmd=list(template['command']);out=runtime/'prompt-prefix-pairs01'/name
   for flag,value in [('--prompt',prompt['text']),('--new-tokens','8'),('--out',str(out))]:cmd[cmd.index(flag)+1]=value
   assert ('--causal-prefix' in cmd)==(mode=='prefix')
   entries.append(dict(model=model,name=prompt['name'],mode=mode,input_tokens=len(ids),output_tokens=8,prompt=prompt['text'],prompt_token_ids=ids,out=str(out),command=cmd,per_trajectory_budget=(prefix_budget if mode=='prefix' else budget)(len(ids),8,REVISIONS[model][1])))
assert len(entries)==16 and len({e['out'] for e in entries})==16
out=root/'prompt-board-plan01';out.mkdir(exist_ok=False)
(out/'plan.json').write_text(json.dumps(dict(status='planned_not_executed',source_commit=templates['source_commit'],entries=entries,software_summary_sha256=prior_hashes,scope='actual FPGA numerical integration across four raw-completion prompts, not language quality benchmark',prerequisites='finish and review active context suite; confirm exclusive idle board and frozen source hashes; execute serially, no reset/retry/fallback'),indent=2)+'\n')
(out/'planner.py').write_bytes(Path(__file__).read_bytes())
(out/'SHA256SUMS').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in sorted(out.iterdir())))
for e in entries:print(e['model'],e['name'],e['mode'],e['input_tokens'],e['per_trajectory_budget']['tiles'])
