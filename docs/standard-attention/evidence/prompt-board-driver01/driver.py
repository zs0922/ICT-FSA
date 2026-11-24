"""Frozen serial diverse-prompt driver. Requires reviewed context suite; no reset/retry."""
from pathlib import Path
import hashlib,json,os,subprocess,sys
r=Path('/home/zhangsi/ICT-FSA/standard-attention-runtime-cb5c4d3f')
p=r/'prefix-prompt-plan01.json'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='3888bfac6939eefdd3a29b62e3e4e9c67a3bf265087bef2fc1cc6203fc909ecf'
plan=json.loads(p.read_text())
assert json.loads((r/'context-prefix-pairs01/completed.json').read_text())=={'status':'six_paired_context_trajectories_checked','pairs':6,'runs':12}
assert not Path('/proc/391359').exists(), 'context driver must have exited'
review=json.loads((r/'context-independent-review01.json').read_text())
assert review['status']=='six_context_pairs_independently_checked'
for model in ('qwen3','deepseek-qwen'):
 for n in (256,512,1024):
  comparison_path=r/f'context-prefix-pairs01/{model}-in{n}-comparison.json'
  assert hashlib.sha256(comparison_path.read_bytes()).hexdigest()==review['comparison_sha256'][f'{model}-in{n}']
manifest=json.loads((r/'source-manifest.json').read_text())
assert manifest['source_commit']==plan['source_commit']
for name,want in manifest['files'].items():assert hashlib.sha256((r/name).read_bytes()).hexdigest()==want,name
owners=subprocess.run(['fuser','/dev/xdma0_user','/dev/xdma0_h2c_0','/dev/xdma0_c2h_0'],capture_output=True,text=True)
assert owners.returncode==1 and not owners.stdout.strip(), 'device owners or fuser failure; no start'
checks=r/'benchmark-tools-a4a3a9e9/examples/standard_attention'
for name,want in {'compare_prefix_model.py': 'f998e93ea7d8996e45d6b55c50966194227747ef0a0956e70c3ffa012a6b1082', 'compare_baseline_matrix.py': 'dfcfd9a0b4a5493849c46e1816e3f322778464c9e803b51e9261bbd993a322f5', 'plan_context_extension.py': 'd422d5530440eaf87aee663f60c05563e516ca9e9fa1205a4b58b001363a583c', 'run_context_extension.py': 'bc5531441884cafae9b34cfed5feecca3657f7383b903860565cdbf4d6c1fe3c', 'summarize_baseline_matrix.py': 'c7c49c57df499a9b045292b7df8144556ca47c26fdd863e28a9ebc6a4ce4474d'}.items():assert hashlib.sha256((checks/name).read_bytes()).hexdigest()==want,name
root=r/'prompt-prefix-pairs01';entries=plan['entries']
assert len(entries)==16 and all(not Path(e['out']).exists() for e in entries)
root.mkdir(exist_ok=False)
(root/'plan.json').write_bytes(p.read_bytes())
(root/'driver.py').write_bytes(Path(__file__).read_bytes())
env=dict(os.environ,PYTHONPATH=str(r/'model-packages-attempt02'))
check=r/'benchmark-tools-a4a3a9e9/examples/standard_attention/compare_prefix_model.py'
for i,e in enumerate(entries):
 name=Path(e['out']).name
 assert Path(e['out']).parent==root
 cmd=list(e['command']);assert cmd[0]==sys.executable
 print('START',name,flush=True)
 with (root/(name+'.log')).open('x') as log:rc=subprocess.run(cmd,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
 (root/(name+'.exit-code.txt')).write_text(str(rc)+'\n')
 if rc:raise SystemExit(rc)
 s=json.loads((Path(e['out'])/'summary.json').read_text())
 assert s['prompt_token_ids']==[e['prompt_token_ids']] and len(s['native_ids'])==e['output_tokens']
 print('COMPLETE',name,flush=True)
 if e['mode']=='prefix':
  assert entries[i-1]['model']==e['model'] and entries[i-1]['name']==e['name'] and entries[i-1]['mode']=='full'
  cmd=[sys.executable,str(check),'--full',entries[i-1]['out'],'--prefix',e['out']]
  with (root/f"{e['model']}-{e['name']}-comparison.json").open('x') as log:
   rc=subprocess.run(cmd,env=env,stdout=log).returncode
  if rc:raise SystemExit(rc)
  print('PAIRED PASS',e['model'],e['name'],flush=True)
(root/'completed.json').write_text(json.dumps({'status':'eight_paired_prompt_trajectories_checked','pairs':8,'runs':16})+'\n')
