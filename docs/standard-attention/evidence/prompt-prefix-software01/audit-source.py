from pathlib import Path
import json,torch,hashlib,subprocess,math,gzip,sys
repo=Path('/home/zhangsi/tmp/FSA-m1/a150-standard-attention')
sys.path.insert(0,str(repo/'examples/standard_attention'))
from plan_context_extension import budget,REVISIONS
from compare_prefix_model import prefix_budget
root=Path('/tmp/fsa-prefix-prompt-pairs01');plan=json.loads((root/'plan.json').read_text())
assert json.loads((root/'completed.json').read_text())['cases']==16
for name,want in plan['source_hashes'].items():
    raw=subprocess.check_output(['git','show',plan['source_commit']+':examples/standard_attention/'+name],cwd=repo)
    assert hashlib.sha256(raw).hexdigest()==want,name
rows=[]
for entry in plan['entries']:
    out=Path(entry['out']);s=json.loads((out/'summary.json').read_text());p=json.loads((out/'provenance.json').read_text())
    lock=json.loads((repo/'examples/standard_attention'/('qwen3_snapshot.json' if entry['model']=='qwen3' else 'deepseek_snapshot.json')).read_text())
    assert p['files']==lock['files'] and p['revision']==lock['revision'] and p['fpga_calls']==0
    t=torch.load(out/'logits.pt',weights_only=True,map_location='cpu');calls=json.loads((out/'calls.json').read_text())
    for key,idskey in [('native_logits','native_token_ids'),('teacher_forced_logits','emulated_teacher_forced_argmax'),('free_logits','emulated_free_token_ids')]:
        assert len(t[key])==len(s[idskey])==8
        for x,token in zip(t[key],s[idskey]):
            assert x.ndim==2 and x.shape[0]==1 and torch.isfinite(x).all() and int(x.argmax())==token
    for a,b,m in zip(t['native_logits'],t['teacher_forced_logits'],s['logit_metrics_same_context']):
        assert a.shape==b.shape
        diff=(a-b).abs()
        for k,v in [('max_abs',float(diff.max())),('mean_abs',float(diff.mean())),('rms',float(torch.sqrt((diff*diff).mean())))]:
            assert math.isfinite(m[k]) and abs(v-m[k])<=max(1e-10,abs(v)*1e-6),(entry['name'],k)
    n=len(s['prompt_token_ids'][0]);traffic=(prefix_budget if entry['mode']=='prefix' else budget)(n,8,REVISIONS[entry['model']][1])
    assert p['causal_prefix'] is (entry['mode']=='prefix')
    for kind in ('teacher_forced','free'):
        records=calls[kind];assert len(records)==traffic['attention_calls']
        for record in records:
            b=record['backend'];assert b['execution']=='software-protocol-emulation'
            assert b['submitted_tiles']==b['completed_tiles']
        for key,want in [('completed_tiles',traffic['tiles']),('uploaded_bytes',traffic['upload_bytes']),('downloaded_bytes',traffic['download_bytes'])]:
            assert sum(r['backend'][key] for r in records)==want
    rows.append(dict(model=entry['model'],case=entry['name'],mode=entry['mode'],input_tokens=n,output_tokens=8,
                     teacher_tokens_match=s['native_token_ids']==s['emulated_teacher_forced_argmax'],
                     free_tokens_match=s['native_token_ids']==s['emulated_free_token_ids'],
                     max_logit_abs=max(m['max_abs'] for m in s['logit_metrics_same_context']),
                     attention_calls_per_trajectory=traffic['attention_calls'],tiles_per_trajectory=traffic['tiles'],fpga_calls=0))
pairs=[]
for i in range(0,len(plan['entries']),2):
    a,b=plan['entries'][i:i+2]
    pa=json.loads((Path(a['out'])/'provenance.json').read_text());pb=json.loads((Path(b['out'])/'provenance.json').read_text())
    assert {k:v for k,v in pa.items() if k!='causal_prefix'}=={k:v for k,v in pb.items() if k!='causal_prefix'}
    sa=json.loads((Path(a['out'])/'summary.json').read_text());sb=json.loads((Path(b['out'])/'summary.json').read_text())
    assert sa['prompt_token_ids']==sb['prompt_token_ids']
    ta=torch.load(Path(a['out'])/'logits.pt',weights_only=True,map_location='cpu')
    tb=torch.load(Path(b['out'])/'logits.pt',weights_only=True,map_location='cpu')
    equal=all(torch.equal(x,y) for k in ta for x,y in zip(ta[k],tb[k]))
    max_diff=max(float((x-y).abs().max()) for k in ta for x,y in zip(ta[k],tb[k]))
    pairs.append(dict(model=a['model'],case=a['name'],all_saved_logits_equal=equal,max_full_prefix_logit_abs=max_diff,full_tiles=rows[i]['tiles_per_trajectory'],prefix_tiles=rows[i+1]['tiles_per_trajectory']))
report={'pairs':pairs,'status':'software_evidence_checked','scope':'pinned pretrained numerical integration, CPU protocol emulation; no hardware/PWL/performance or language-quality claim','cases':rows}
(root/'audit.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
