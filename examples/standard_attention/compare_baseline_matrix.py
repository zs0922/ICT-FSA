"""Compare complete, matched frozen/candidate matrices; never access hardware."""
import argparse
import csv
import json
from pathlib import Path
from summarize_baseline_matrix import summarize

MATCH_FIELDS=('model','repo','revision','model_files','torch','transformers','threads','prompt',
              'bitstream_sha256_operator_confirmed','device','bdf','workspace','numeric_policy',
              'dry_run','benchmark_pairs','benchmark_warmups','mmio_module_sha256')
ALLOWED_SOURCE_CHANGES={'backend.py','qk_layout.py'}

def check_provenance(old,new):
    for field in MATCH_FIELDS:
        if field not in old or old[field]!=new.get(field):raise ValueError(f'provenance mismatch: {field}')
    if old['dry_run']:raise ValueError('dry run cannot establish performance')
    if old['source_hashes'].keys()!=new['source_hashes'].keys():raise ValueError('source set mismatch')
    changed={k for k in old['source_hashes'] if old['source_hashes'][k]!=new['source_hashes'][k]}
    if changed-ALLOWED_SOURCE_CHANGES:raise ValueError(f'unexpected source changes: {sorted(changed)}')
    return sorted(changed)

def read_protocol(out):
    rows=[]
    with (out/'benchmark/samples.jsonl').open() as f:
        for line in f:
            r=json.loads(line)
            if r['status']!='completed':raise ValueError('failed sample')
            v=r['result']
            rows.append({'phase':r['phase'],'pair':r['pair'],'backend':r['backend'],
                         'tokens':v['token_ids'],'accounting':v['accounting']})
    expected=[]
    for phase,count in [('session_cold',1),('warmup',3),('measured',10)]:
        for i in range(count):
            for b in (('native','fpga') if i%2==0 else ('fpga','native')):expected.append((phase,i,b))
    if [(r['phase'],r['pair'],r['backend']) for r in rows]!=expected:raise ValueError('incomplete/duplicate/reordered protocol')
    return rows

def compare_case(old,new):
    for k in ('model','name','input_tokens','output_tokens','prompt'):
        if old[k]!=new[k]:raise ValueError(f'workload mismatch: {k}')
    op,np=Path(old['out']),Path(new['out'])
    changed=check_provenance(json.loads((op/'provenance.json').read_text()),json.loads((np/'provenance.json').read_text()))
    os,ns=summarize(old),summarize(new)
    for s in (os,ns):
        if s['status']!='completed':raise ValueError('matrix case incomplete')
        if not s['free_tokens_match_native'] or s['measured_token_agreement']!={'matching_pairs':10,'complete_pairs':10}:
            raise ValueError('token divergence needs separate numerical review')
    for a,b in zip(read_protocol(op),read_protocol(np)):
        if a['tokens']!=b['tokens']:raise ValueError('cross-version token divergence')
        if a['backend']=='fpga':
            for k in ('attention_dispatches','submitted_tiles','completed_tiles','uploaded_bytes','downloaded_bytes'):
                if a['accounting'][k]!=b['accounting'][k]:raise ValueError(f'workload accounting changed: {k}')
    a,b=os['backends']['fpga'],ns['backends']['fpga']
    return {'model':old['model'],'case':old['name'],'input_tokens':old['input_tokens'],'output_tokens':old['output_tokens'],
        'changed_source_files':changed,'baseline':os,'candidate':ns,
        'request_median_speedup':a['request_seconds']['p50']/b['request_seconds']['p50'],
        'ttft_median_speedup':a['ttft_seconds']['p50']/b['ttft_seconds']['p50'],
        'generated_throughput_ratio':b['generated_tokens_per_second']/a['generated_tokens_per_second'],
        'native_request_median_ratio':os['backends']['native']['request_seconds']['p50']/ns['backends']['native']['request_seconds']['p50'],
        'numerical_scope':'same generated tokens and complete counters; inspect saved same-context logits; not broad model quality',
        'hardware_cycles':None}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();old=json.loads(a.baseline.read_text())['entries'];new=json.loads(a.candidate.read_text())['entries']
    def keyed(entries):
        d={(x['model'],x['name']):x for x in entries}
        if len(d)!=len(entries):raise ValueError('duplicate cases')
        return d
    om,nm=keyed(old),keyed(new)
    if om.keys()!=nm.keys() or len(om)!=6:raise ValueError('expected matching six-case matrices')
    cases=[compare_case(om[k],nm[k]) for k in om]
    a.out.mkdir(parents=True,exist_ok=False)
    (a.out/'comparison.json').write_text(json.dumps({'scope':'matched single-stream host-path comparison; no physical-cycle or general quality claim','cases':cases},indent=2)+'\n')
    with (a.out/'comparison.csv').open('w') as f:
        w=csv.writer(f);w.writerow(['model','case','input_tokens','output_tokens','baseline_tokens_s','candidate_tokens_s','request_median_speedup','ttft_median_speedup','native_request_median_ratio'])
        for c in cases:w.writerow([c['model'],c['case'],c['input_tokens'],c['output_tokens'],c['baseline']['backends']['fpga']['generated_tokens_per_second'],c['candidate']['backends']['fpga']['generated_tokens_per_second'],c['request_median_speedup'],c['ttft_median_speedup'],c['native_request_median_ratio']])
    print('COMPLETE: matched six-case comparison; inspect numerical scope and CPU timing drift')
if __name__=='__main__':main()
