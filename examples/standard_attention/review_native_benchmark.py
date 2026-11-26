"""Read-only audit of the frozen75b493ed Python/native submission matrix."""
import argparse,csv,hashlib,json,math,statistics,subprocess
from pathlib import Path
import torch
from audit_saved_model_result import audit
from compare_prefix_benchmark import check_samples
from compare_baseline_matrix import MATCH_FIELDS

def review(root,repo,commit,out):
    root,repo,out=map(Path,(root,repo,out));out.mkdir(parents=True,exist_ok=False)
    torch.set_num_threads(4)
    def source(name):return subprocess.check_output(['git','show',commit+':examples/standard_attention/'+name],cwd=repo)
    build=json.loads((root/'native-build01/build.json').read_text())
    if hashlib.sha256(source('native_shadow.c')).hexdigest()!=build['source_sha256']:raise ValueError('native build source mismatch')
    rows=[];pairs=[]
    for length,outputs in ((32,4),(128,4),(128,32),(128,128)):
        prov=[];protocols=[];tensors=[];case_rows=[];audits=[]
        for mode in ('python','native'):
            path=root/f'bench-in{length}-out{outputs}-{mode}-attempt01'
            p=json.loads((path/'provenance.json').read_text());prov.append(p)
            required={'run_pretrained_fpga.py','benchmark_requests.py','run_pretrained_emulation.py','llama_instruct_snapshot.json','backend.py','transformers_adapter.py','xdma_transport.py','mmio.py','descriptor.py','qk_layout.py','value_layout.py','output_layout.py'}
            if set(p['source_hashes'])!=required:raise ValueError('missing/extra provenance source')
            if p['model']!='llama-instruct' or p['causal_prefix'] is not True:raise ValueError('wrong workload')
            if mode=='native':
                if p['native_shadow_library']!=build['binary'] or p['native_shadow_sha256']!=build['binary_sha256']:raise ValueError('binary provenance mismatch')
                if set(p['native_shadow_sources'])!={'native_shadow.py','native_shadow.c'}:raise ValueError('helper sources missing')
                for n,h in p['native_shadow_sources'].items():
                    if hashlib.sha256(source(n)).hexdigest()!=h:raise ValueError('helper source mismatch')
            elif any(p[k] is not None for k in ('native_shadow_library','native_shadow_sha256','native_shadow_sources')):raise ValueError('baseline used native helper')
            audits.append(audit(path,repo,commit,length,outputs))
            protocols.append(check_samples(path,length=length,outputs=outputs,heads=32,prefix=True,layers=16,head_dim=64))
            tensors.append(torch.load(path/'logits.pt',weights_only=True,map_location='cpu'))
            records=[json.loads(l) for l in (path/'benchmark/samples.jsonl').open()]
            for backend in ('native','fpga'):
                measured=[r['result'] for r in records if r['phase']=='measured' and r['backend']==backend]
                if len(measured)!=10:raise ValueError('requires10 measurements')
                requests=[v['request']['request_seconds'] for v in measured]
                ttfts=[v['request']['ttft_seconds'] for v in measured]
                dec=[sum(v['request']['inter_token_seconds']) for v in measured]
                stage={}
                if backend=='fpga':
                    keys=('prepare_seconds','upload_seconds','control_submit_seconds','control_wait_seconds','download_seconds','total_seconds')
                    stage={k:statistics.mean(sum(h['timing'][k] for c in v['calls'] for h in c['backend']['head_traces']) for v in measured) for k in keys}
                    stage['head_other_seconds']=stage['total_seconds']-sum(stage[k] for k in keys[:-1])
                    stage['outside_heads_seconds']=statistics.mean(requests)-stage['total_seconds']
                row=dict(model='Llama-3.2-1B-Instruct',input_tokens=length,output_tokens=outputs,submit_mode=mode,backend='CPU' if backend=='native' else 'FPGA+CPU',ttft_p50_s=statistics.median(ttfts),decode_tokens_s=10*(outputs-1)/sum(dec),including_prefill_tokens_s=10*outputs/sum(requests),request_p50_s=statistics.median(requests),request_mean_s=statistics.mean(requests),decode_p50_s=statistics.median(dec),measured_total_s=sum(requests),stages_mean_s=stage)
                rows.append(row);case_rows.append(row)
        for f in (*MATCH_FIELDS,'source_hashes','causal_prefix','chat_template','chat_template_date'):
            if prov[0][f]!=prov[1][f]:raise ValueError('unmatched '+f)
        if any(a['tokens']!=b['tokens'] for a,b in zip(*protocols)):raise ValueError('cross-mode sample tokens differ')
        for k in ('native','teacher_forced','free'):
            if not all(torch.equal(a,b) for a,b in zip(tensors[0][k],tensors[1][k])):raise ValueError('cross-mode logits differ')
        cpu0,fpga0,cpu1,fpga1=case_rows
        pairs.append(dict(input_tokens=length,output_tokens=outputs,numerical_audits=audits,raw_logits_bitwise_equal=True,request_speedup=fpga0['request_p50_s']/fpga1['request_p50_s'],cpu_request_ratio=cpu0['request_p50_s']/cpu1['request_p50_s'],submit_mean_speedup=fpga0['stages_mean_s']['control_submit_seconds']/fpga1['stages_mean_s']['control_submit_seconds']))
        print('CHECKED',length,outputs,flush=True)
    report=dict(status='four_pairs_independently_checked',source=commit,rows=rows,pairs=pairs,scope='fixed-count greedy batch1; same bit and schedule; sequential session drift; not EOS throughput, broad quality or physical recovery')
    (out/'review.json').write_text(json.dumps(report,indent=2)+'\n')
    fields=[k for k in rows[0] if k!='stages_mean_s']
    with (out/'metrics.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore',lineterminator='\n');w.writeheader();w.writerows(rows)
    with (out/'stages.csv').open('w') as f:
        keys=list(next(r['stages_mean_s'] for r in rows if r['stages_mean_s']));w=csv.writer(f,lineterminator="\n");w.writerow(['input_tokens','output_tokens','submit_mode','request_mean_s',*keys])
        for r in rows:
            if r['stages_mean_s']:w.writerow([r['input_tokens'],r['output_tokens'],r['submit_mode'],r['request_mean_s'],*[r['stages_mean_s'][k] for k in keys]])
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True);p.add_argument('--repo',required=True);p.add_argument('--commit',default='75b493ed');p.add_argument('--out',required=True);a=p.parse_args();review(a.root,a.repo,a.commit,a.out)
