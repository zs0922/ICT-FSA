"""Summarize retained paired samples without claiming hardware cycles or quality acceptance."""
import argparse
import csv
import json
from pathlib import Path

def quantile(values,p):
    if not values:return None
    a=sorted(values);x=(len(a)-1)*p;i=int(x);j=min(i+1,len(a)-1)
    return a[i]+(a[j]-a[i])*(x-i)

def stats(values):
    return dict(n=len(values),mean=sum(values)/len(values) if values else None,
                **{k:quantile(values,p) for k,p in [('p50',.5),('p90',.9),('p95',.95),('p99',.99)]},
                min=min(values) if values else None,max=max(values) if values else None)

def summarize(case):
    p=Path(case['out']);samples=p/'benchmark/samples.jsonl'
    if not samples.is_file():return {'status':'not_started'}
    layers=28
    if (p/'provenance.json').is_file():
        provenance=json.loads((p/'provenance.json').read_text())
        if provenance.get('model')=='llama-instruct':
            if provenance.get('revision')!='9213176726f574b556790deb65791e0c5aa438b6':
                raise ValueError('unsupported Llama revision')
            layers=16
    rows=[]
    with samples.open() as f:
        for line in f:
            try:r=json.loads(line)
            except json.JSONDecodeError:raise ValueError(f'incomplete sample: {samples}')
            if r['status']!='completed':return {'status':'failed_sample','row':{k:v for k,v in r.items() if k!='result'}}
            v=r['result'];acc=v['accounting']
            if r['backend']=='fpga':
                if acc['attention_dispatches']!=layers*case['output_tokens']:raise ValueError('missing model attention calls')
                if acc['submitted_tiles']!=acc['completed_tiles']:raise ValueError('incomplete tiles')
                if len(v['calls'])!=acc['attention_dispatches'] or sum(c['backend']['completed_tiles'] for c in v['calls'])!=acc['completed_tiles']:raise ValueError('accounting mismatch')
                if any(c['backend']['execution']!='xdma-sa01-unverified-image' or c['backend']['submitted_tiles']!=c['backend']['completed_tiles'] for c in v['calls']):raise ValueError('invalid FPGA evidence')
            rows.append({**{k:r[k] for k in ('phase','pair','backend')},'request':v['request'],'tokens':v['token_ids'],'accounting':acc})
    result={'status':'samples_pending','sample_count':len(rows),'backends':{}}
    if len(rows)==28 and (p/'summary.json').is_file():
        s=json.loads((p/'summary.json').read_text())
        if s['status']!='completed_measurement':raise ValueError('runner did not complete')
        result['status']='completed'
        result['same_context_logit_metrics']=s['same_context_logit_metrics']
        result['free_tokens_match_native']=s['free_ids']==s['native_ids']
        actual=len(s['prompt_token_ids'][0])
        if actual!=case['input_tokens']:raise ValueError('input token count mismatch')
    pairs={}
    for r in rows:
        if r['phase']=='measured':pairs.setdefault(r['pair'],{})[r['backend']]=r['tokens']
    result['measured_token_agreement']={'matching_pairs':sum(v.get('native')==v.get('fpga') for v in pairs.values() if len(v)==2),'complete_pairs':sum(len(v)==2 for v in pairs.values())}
    for backend in ('native','fpga'):
        a=[r for r in rows if r['phase']=='measured' and r['backend']==backend]
        if not a:continue
        requests=[r['request'] for r in a]
        elapsed=sum(r['request_seconds'] for r in requests)
        itls=[t for r in requests for t in r['inter_token_seconds']]
        b={'request_seconds':stats([r['request_seconds'] for r in requests]),
           'ttft_seconds':stats([r['ttft_seconds'] for r in requests]),
           'inter_token_seconds':stats(itls),
           'tpot_per_request_seconds':stats([sum(r['inter_token_seconds'])/len(r['inter_token_seconds']) for r in requests if r['inter_token_seconds']]),
           'generated_tokens_per_second':sum(r['generated_tokens'] for r in requests)/elapsed,
           'decode_tokens_per_second':len(itls)/sum(itls) if itls else None,
           'requests_per_second':len(a)/elapsed,
           'session_cold_request':[r['request'] for r in rows if r['phase']=='session_cold' and r['backend']==backend],
           'hardware_cycles':None,'hardware_bubble_pct':None}
        if backend=='fpga':
            b['head_stage_seconds']={k:stats([r['accounting']['head_timing_seconds'][k] for r in a]) for k in a[0]['accounting']['head_timing_seconds']}
            b['accounting']={k:stats([r['accounting'][k] for r in a]) for k in ('attention_dispatches','submitted_tiles','completed_tiles','uploaded_bytes','downloaded_bytes')}
        result['backends'][backend]=b
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--matrix',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();manifest=json.loads(a.matrix.read_text())
    result={'scope':'single-stream fixed-token paired benchmark; no model load/tokenization/server queue; CPU eager FP32 vs explicit FPGA mixed precision',
            'percentile_method':'linear interpolation; only10 measured requests/backend, p95/p99 are descriptive not reliable tail-SLA estimates',
            'cases':[{**{k:e[k] for k in ('model','name','input_tokens','output_tokens')},**summarize(e)} for e in manifest['entries']]}
    a.out.mkdir(parents=True,exist_ok=False)
    (a.out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    with (a.out/'summary.csv').open('w') as f:
        w=csv.writer(f);w.writerow(['model','case','input_tokens','output_tokens','backend','requests','request_p50_s','request_p95_s','ttft_p50_s','ttft_p95_s','itl_p50_s','itl_p95_s','generated_tokens_per_s','decode_tokens_per_s'])
        for c in result['cases']:
            for name,b in c.get('backends',{}).items():
                w.writerow([c['model'],c['name'],c['input_tokens'],c['output_tokens'],name,b['request_seconds']['n'],b['request_seconds']['p50'],b['request_seconds']['p95'],b['ttft_seconds']['p50'],b['ttft_seconds']['p95'],b['inter_token_seconds']['p50'],b['inter_token_seconds']['p95'],b['generated_tokens_per_second'],b['decode_tokens_per_second']])
    print(json.dumps({'cases':[{k:c[k] for k in ('model','name','status')} for c in result['cases']]},indent=2))
if __name__=='__main__':main()
