from pathlib import Path
import hashlib,json,os,subprocess,sys
r=Path('/home/zhangsi/ICT-FSA/standard-attention-runtime-cb5c4d3f')
checks=r/'benchmark-tools-a4a3a9e9/examples/standard_attention'
assert json.loads((r/'model-prefix-pairs01/completed.json').read_text())=={'status':'four_paired_model_trajectories_checked','pairs':4,'runs':8}
for model in ('qwen3','deepseek-qwen'):
    for length in (32,128):
        assert json.loads((r/f'model-prefix-pairs01/{model}-in{length}-comparison.json').read_text())['status']=='paired_model_trajectory_pass'
manifest=json.loads((r/'source-manifest.json').read_text())
for name,want in manifest['files'].items():assert hashlib.sha256((r/name).read_bytes()).hexdigest()==want,name
root=r/'benchmark-prefix-pairs01';root.mkdir(exist_ok=False)
env=dict(os.environ,PYTHONPATH=str(r/'model-packages-attempt02'))
entries=[]
for e in json.loads((r/'model-prefix-pairs01/plan.json').read_text())['entries']:
    e=dict(e);cmd=list(e['command']);cmd[0]=sys.executable
    out=root/Path(e['out']).name;cmd[cmd.index('--out')+1]=str(out)
    cmd+=['--benchmark-pairs','10','--benchmark-warmups','3'];e.update(out=str(out),command=cmd);entries.append(e)
assert len(entries)==8
(root/'plan.json').write_text(json.dumps({'source_commit':manifest['source_commit'],'checker_commit':'a4a3a9e9','runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'entries':entries,'scope':'four same-source full/prefix benchmark pairs; each mode cold+3warm+10 measured CPU/FPGA pairs'},indent=2)+'\n')
for i,e in enumerate(entries):
    name=Path(e['out']).name;print('START',name,flush=True)
    with (root/(name+'.log')).open('x') as log:rc=subprocess.run(e['command'],env=env,stdout=log,stderr=subprocess.STDOUT).returncode
    (root/(name+'.exit-code.txt')).write_text(str(rc)+'\n')
    if rc:raise SystemExit(rc)
    s=json.loads((Path(e['out'])/'summary.json').read_text())
    assert len(s['prompt_token_ids'][0])==e['input_tokens'] and len(s['native_ids'])==e['output_tokens']
    print('COMPLETE',name,flush=True)
    if e['mode']=='prefix':
        cmd=[sys.executable,str(checks/'compare_prefix_benchmark.py'),'--full',entries[i-1]['out'],'--prefix',e['out']]
        with (root/(e['model']+'-in'+str(e['input_tokens'])+'-comparison.json')).open('x') as log:
            rc=subprocess.run(cmd,env=env,stdout=log).returncode
        if rc:raise SystemExit(rc)
        print('PAIRED CHECK COMPLETE',e['model'],e['input_tokens'],flush=True)
(root/'completed.json').write_text(json.dumps({'status':'four_paired_benchmarks_checked','pairs':4,'runs':8})+'\n')
