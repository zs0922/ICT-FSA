"""Compare complete same-source full/prefix request measurements; read-only."""
import argparse
import json
import math
from pathlib import Path
from compare_prefix_model import compare as compare_trajectories, prefix_budget
from compare_baseline_matrix import read_protocol
from plan_context_extension import budget, REVISIONS
from summarize_baseline_matrix import summarize


def check_samples(root, *, length, outputs, heads, prefix, layers=28, head_dim=128):
    root=Path(root)
    protocol=read_protocol(root)  # exact cold +3 warm +10 measured alternating pairs
    want=(prefix_budget if prefix else budget)(length,outputs,heads,layers=layers,head_dim=head_dim)
    with (root/'benchmark/samples.jsonl').open() as f:
        rows=[json.loads(line) for line in f]
    for row in rows:
        value=row['result']; timing=value['request']; acc=value['accounting']
        if len(value['token_ids'])!=outputs or timing['generated_tokens']!=outputs:
            raise ValueError('incomplete generated tokens')
        intervals=timing['inter_token_seconds']
        if len(intervals)!=outputs-1:
            raise ValueError('incomplete inter-token timing')
        for number in (timing['request_seconds'],timing['ttft_seconds'],*intervals):
            if isinstance(number,bool) or not isinstance(number,(int,float)) or not math.isfinite(number) or number<=0:
                raise ValueError('invalid request timing')
        if not math.isclose(timing['request_seconds'],timing['ttft_seconds']+sum(intervals),rel_tol=1e-9,abs_tol=1e-6):
            raise ValueError('inconsistent timing boundary')
        if row['backend']=='native':
            if acc['attention_dispatches']!=0 or value['calls']:
                raise ValueError('native sample contains attention backend calls')
            continue
        calls=value['calls']
        if len(calls)!=want['attention_calls'] or acc['attention_dispatches']!=want['attention_calls']:
            raise ValueError('missing attention dispatches')
        for key,expected in [('submitted_tiles',want['tiles']),('completed_tiles',want['tiles']),
                             ('uploaded_bytes',want['upload_bytes']),('downloaded_bytes',want['download_bytes'])]:
            if acc[key]!=expected or sum(c['backend'][key] for c in calls)!=expected:
                raise ValueError('schedule accounting mismatch: '+key)
        if any(c['backend']['execution']!='xdma-sa01-unverified-image' or
               c['backend']['submitted_tiles']!=c['backend']['completed_tiles'] for c in calls):
            raise ValueError('incomplete/non-XDMA attention call')
    for i in range(0,len(protocol),2):
        if protocol[i]['tokens']!=protocol[i+1]['tokens']:
            raise ValueError('native/FPGA sample token divergence')
    return protocol


def compare(full,prefix):
    numerical=compare_trajectories(full,prefix)
    length=numerical['input_tokens'];outputs=numerical['output_tokens'];model=numerical['model']
    reports=[];protocols=[]
    for root,mode in ((Path(full),False),(Path(prefix),True)):
        p=json.loads((root/'provenance.json').read_text())
        if p['benchmark_pairs']!=10 or p['benchmark_warmups']!=3:
            raise ValueError('requires exact 10 pairs and 3 warmups')
        dimensions=dict(heads=32,layers=16,head_dim=64) if model=='llama-instruct' else dict(heads=REVISIONS[model][1])
        protocols.append(check_samples(root,length=length,outputs=outputs,prefix=mode,**dimensions))
        report=summarize(dict(out=str(root),input_tokens=length,output_tokens=outputs))
        if report['status']!='completed':raise ValueError('incomplete benchmark')
        reports.append(report)
    if any(a['tokens']!=b['tokens'] for a,b in zip(*protocols)):
        raise ValueError('cross-schedule sample token divergence')
    full_metrics,prefix_metrics=(r['backends']['fpga'] for r in reports)
    return dict(status='paired_prefix_benchmark_checked',numerical=numerical,full=reports[0],prefix=reports[1],
                request_median_speedup=full_metrics['request_seconds']['p50']/prefix_metrics['request_seconds']['p50'],
                ttft_median_speedup=full_metrics['ttft_seconds']['p50']/prefix_metrics['ttft_seconds']['p50'],
                generated_throughput_ratio=prefix_metrics['generated_tokens_per_second']/full_metrics['generated_tokens_per_second'],
                native_request_median_ratio=reports[0]['backends']['native']['request_seconds']['p50']/reports[1]['backends']['native']['request_seconds']['p50'],
                hardware_cycles=None,hardware_bubble_pct=None,
                scope='same-source schedule comparison; sequential session drift retained; 10-pair tail percentiles are descriptive, not SLA or broad quality acceptance')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--full',type=Path,required=True);p.add_argument('--prefix',type=Path,required=True)
    a=p.parse_args();print(json.dumps(compare(a.full,a.prefix),indent=2))

if __name__=='__main__':main()
