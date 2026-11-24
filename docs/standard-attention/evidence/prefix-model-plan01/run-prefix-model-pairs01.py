from pathlib import Path
import hashlib,json,os,subprocess,sys
r=Path('/home/zhangsi/ICT-FSA/standard-attention-runtime-cb5c4d3f')
base=Path('/home/zhangsi/ICT-FSA/standard-attention-runtime-255c05b1')
assert json.loads((r/'attention-pair-comparison01.json').read_text())['status']=='paired_attention_pass'
assert (r/'attention-pair-comparison01.exit-code.txt').read_text().strip()=='0'
manifest=json.loads((r/'source-manifest.json').read_text())
for name,want in manifest['files'].items():assert hashlib.sha256((r/name).read_bytes()).hexdigest()==want,name
jobroot=r/'model-prefix-pairs01';jobroot.mkdir(exist_ok=False)
env=dict(os.environ,PYTHONPATH=str(r/'model-packages-attempt02'))
original=json.loads((base/'candidate-matrix01/matrix.json').read_text())['entries']
entries=[]
for old in original:
    if old['input_tokens'] not in (32,128):continue
    for mode in ('full','prefix'):
        out=jobroot/(old['model']+'-in'+str(old['input_tokens'])+'-out4-'+mode)
        cmd=list(old['command']);cmd[0]=sys.executable
        for i,s in enumerate(cmd):
            if isinstance(s,str) and s.startswith(str(base)):cmd[i]=str(r)+s[len(str(base)):]
        cmd[cmd.index('--out')+1]=str(out);cmd[cmd.index('--new-tokens')+1]='4'
        for option in ('--benchmark-pairs','--benchmark-warmups'):
            i=cmd.index(option);del cmd[i:i+2]
        if mode=='prefix':cmd.append('--causal-prefix')
        entries.append(dict(model=old['model'],input_tokens=old['input_tokens'],output_tokens=4,mode=mode,out=str(out),command=cmd))
assert len(entries)==8
(jobroot/'plan.json').write_text(json.dumps({'source_commit':manifest['source_commit'],'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'scope':'same-source paired32/128 numerical trajectories; no repeated timing acceptance','entries':entries},indent=2)+'\n')
for i,e in enumerate(entries):
    print('START',Path(e['out']).name,flush=True)
    with (jobroot/(Path(e['out']).name+'.log')).open('x') as log:
        rc=subprocess.run(e['command'],env=env,stdout=log,stderr=subprocess.STDOUT).returncode
    (jobroot/(Path(e['out']).name+'.exit-code.txt')).write_text(str(rc)+'\n')
    if rc:raise SystemExit(rc)
    summary=json.loads((Path(e['out'])/'summary.json').read_text())
    assert len(summary['prompt_token_ids'][0])==e['input_tokens']
    assert len(summary['native_ids'])==e['output_tokens']
    print('COMPLETE',Path(e['out']).name,flush=True)
    if e['mode']=='prefix':
        compare=[sys.executable,str(r/'examples/standard_attention/compare_prefix_model.py'),'--full',entries[i-1]['out'],'--prefix',e['out']]
        name=e['model']+'-in'+str(e['input_tokens'])+'-comparison.json'
        with (jobroot/name).open('x') as log:rc=subprocess.run(compare,env=env,stdout=log).returncode
        if rc:raise SystemExit(rc)
        print('PAIRED PASS',e['model'],e['input_tokens'],flush=True)
(jobroot/'completed.json').write_text(json.dumps({'status':'four_paired_model_trajectories_checked','pairs':4,'runs':8})+'\n')
