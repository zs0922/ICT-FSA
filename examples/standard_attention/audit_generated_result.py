"""Read-only source/logit/EOS/dispatch audit for the standard generate client."""
import argparse,hashlib,json,math,subprocess
from pathlib import Path
import torch
from generation_reference import native_consistency,validate_reference
from run_pretrained_emulation import MODELS
from plan_context_extension import budget
from compare_prefix_model import prefix_budget


# The frozen generate runner records exactly these implementation sources plus
# its model lock. Checking only entries supplied by the result accepts omissions.
REQUIRED_SOURCES=frozenset((
    "run_pretrained_generate.py", "standard_generate.py", "generation_reference.py",
    "test_backend.py", "run_pretrained_emulation.py", "run_pretrained_fpga.py",
    "backend.py", "transformers_adapter.py", "xdma_transport.py", "mmio.py",
    "descriptor.py", "qk_layout.py", "value_layout.py", "output_layout.py"))

def review_data(p,s,c,t,cfg):
    if s.get('status')!='completed_numerical_measurement' or not s.get('token_ids_match') or not s.get('native_repeat_consistent'):
        raise ValueError('incomplete/failed generation')
    mode=p['mode']
    if type(p['causal_prefix']) is not bool or type(p['max_new_tokens']) is not int or p['max_new_tokens']<1:
        raise ValueError('invalid schedule/output limit')
    if mode not in ('software','fpga') or s['device_access_possible']!=(mode=='fpga'):
        raise ValueError('wrong device-access mode')
    ids=s['prompt_token_ids']
    if len(ids)!=1 or not ids[0] or any(type(v) is not int or v<0 for v in ids[0]):raise ValueError('invalid input IDs')
    length=len(ids[0]);count=len(s['native']['token_ids']);limit=p['max_new_tokens']
    if not 1<=count<=limit:raise ValueError('invalid generated count')
    vocab=cfg.get('vocab_size',t['native'][0].shape[-1])
    for kind in ('native','native_repeat','backend'):
        record=s[kind];tokens=record['token_ids'];eos=record['eos_token_ids']
        if len(tokens)!=count or len(t[kind])!=count or tokens!=s['native']['token_ids']:
            raise ValueError('trajectory length/token mismatch')
        if any(type(v) is not int or not 0<=v<vocab for v in tokens+eos) or not eos:
            raise ValueError('invalid token/EOS IDs')
        if record['input_tokens']!=length or record['max_new_tokens']!=limit or record['attention_mask_explicit'] is not True:
            raise ValueError('generation input/limit/mask metadata mismatch')
        stops=[i for i,v in enumerate(tokens) if v in eos]
        if not ((record['stop_reason']=='eos' and stops==[count-1]) or
                (record['stop_reason']=='max_new_tokens' and not stops and count==limit)):
            raise ValueError('EOS stop or length-bound violation')
        for x,token in zip(t[kind],tokens):
            if x.dtype!=torch.float32 or x.shape!=(1,vocab) or not torch.isfinite(x).all() or int(x.argmax())!=token:
                raise ValueError('raw logits disagree with tokens/vocabulary')
    if not native_consistency(s['native'],s['native_repeat'],t['native'],t['native_repeat'])['passed']:
        raise ValueError('native raw repeats disagree')
    metrics=s['same_context_logit_metrics']
    if len(metrics)!=count:raise ValueError('missing logit metrics')
    errors=[]
    for a,b,m in zip(t['native'],t['backend'],metrics):
        diff=(a-b).abs();maximum=float(diff.max());mean=float(diff.mean())
        if not math.isfinite(m['max_abs']) or not math.isfinite(m['mean_abs']) or maximum!=m['max_abs'] or not math.isclose(mean,m['mean_abs'],rel_tol=8*torch.finfo(diff.dtype).eps,abs_tol=0):
            raise ValueError('reported logit metrics disagree with saved tensors')
        errors.append(maximum)
    layers=cfg['num_hidden_layers'];heads=cfg['num_attention_heads']
    dim=cfg.get('head_dim',cfg.get('hidden_size',0)//heads)
    if len(c)!=layers*count or s['accounting']['attention_dispatches']!=layers*count:
        raise ValueError('missing model attention dispatches')
    execution='xdma-sa01-unverified-image' if mode=='fpga' else 'software-protocol-emulation'
    sums={k:0 for k in ('submitted_tiles','completed_tiles','output_tiles','uploaded_bytes','downloaded_bytes')}
    for i,call in enumerate(c):
        step,layer=divmod(i,layers);q=length if step==0 else 1;kv=length+step
        if (call['layer'],call['query_length'],call['kv_length'],call['query_start'])!=(layer,q,kv,0 if step==0 else kv-1):
            raise ValueError('wrong cache/query/layer progression')
        b=call['backend'];traces=b['head_traces']
        if b['execution']!=execution or b['heads']!=heads or len(traces)!=heads:
            raise ValueError('nonmatching backend/head evidence')
        qb=(q+15)//16;kb=(kv+15)//16
        tiles=(qb*(qb+1)//2 if p['causal_prefix'] and step==0 else qb*kb)*heads
        outputs=qb*heads
        expected=dict(submitted_tiles=tiles,completed_tiles=tiles,output_tiles=outputs,uploaded_bytes=tiles*dim*128,downloaded_bytes=outputs*dim*64)
        for key,want in expected.items():
            if type(b[key]) is not int or b[key]!=want or any(type(h[key]) is not int or h[key]!=want//heads for h in traces) or sum(h[key] for h in traces)!=want:
                raise ValueError('per-layer/head traffic mismatch: '+key)
            sums[key]+=want
        schedule='causal-prefix-experimental' if p['causal_prefix'] else 'full-grid'
        if any(h['execution']!=execution or h['schedule']!=schedule or h['submitted_tiles']!=h['completed_tiles'] for h in traces):
            raise ValueError('incomplete or wrongly scheduled head')
    want=(prefix_budget if p['causal_prefix'] else budget)(length,count,heads,layers=layers,head_dim=dim)
    for key,n in [('submitted_tiles',want['tiles']),('completed_tiles',want['tiles']),('uploaded_bytes',want['upload_bytes']),('downloaded_bytes',want['download_bytes'])]:
        if sums[key]!=n or (mode=='fpga' and s['accounting'].get(key)!=n):raise ValueError('total traffic mismatch')
    if s['accounting']['completed_tiles']!=want['tiles']:raise ValueError('completed count mismatch')
    if mode=='software' and s['accounting'].get('fpga_calls')!=0:raise ValueError('software case claims FPGA calls')
    return dict(mode=mode,input_tokens=length,generated_tokens=count,stop_reason=s['native']['stop_reason'],
                attention_dispatches=layers*count,output_tiles=sums['output_tiles'],traffic=want,max_logit_abs=max(errors))


def audit(result,repo,commit,reference=None):
    result=Path(result);p=json.loads((result/'provenance.json').read_text());s=json.loads((result/'summary.json').read_text())
    resolved=subprocess.check_output(['git','rev-parse','--verify',commit+'^{commit}'],cwd=repo,text=True).strip()
    def source(path):return subprocess.check_output(['git','show',resolved+':'+path],cwd=repo)
    lock_name,cfg=MODELS[p['model']]
    if set(p.get('source_hashes',{})) != REQUIRED_SOURCES | {lock_name}:
        raise ValueError('incomplete or unexpected source manifest')
    for name,want in p['source_hashes'].items():
        if Path(name).name!=name or hashlib.sha256(source('examples/standard_attention/'+name)).hexdigest()!=want:
            raise ValueError('source mismatch: '+name)
    lock=json.loads(source('examples/standard_attention/'+lock_name))
    if (p['repo'],p['revision'],p['model_files'])!=(lock['repo'],lock['revision'],lock['files']):raise ValueError('model lock mismatch')
    t=torch.load(result/'logits.pt',weights_only=True,map_location='cpu');c=json.loads((result/'calls.json').read_text())
    checked=review_data(p,s,c,t,cfg)
    if p['mode']=='fpga':
        if s.get('reference_check',{}).get('status')!='native_reference_bitwise_match' or s['reference_check'].get('result')!=p.get('reference_result'):
            raise ValueError('missing or inconsistent reference-check metadata')
        if reference is None:raise ValueError('independent FPGA audit requires local reference result copy')
        match=validate_reference(reference,p,s['native'],t['native'],s['prompt_token_ids'])
        if match['files']!=s['reference_check']['files']:raise ValueError('reference fingerprints differ')
        if hashlib.sha256(source('generators/fsa/python/fsa/xdma_mmio.py')).hexdigest()!=p['mmio_module_sha256']:
            raise ValueError('MMIO source mismatch')
    return dict(status=p['mode']+'_generate_evidence_checked',source_commit=resolved,**checked,
        scope='saved source/model/EOS/cache/traffic audit; no physical image attestation, recovery or broad language-quality claim')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--result',type=Path,required=True);ap.add_argument('--repo',type=Path,required=True)
    ap.add_argument('--commit',required=True);ap.add_argument('--reference-result',type=Path);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();value=audit(a.result,a.repo,a.commit,a.reference_result)
    with a.out.open('x') as f:json.dump(value,f,indent=2);f.write('\n')
    print(json.dumps(value,indent=2))

if __name__=='__main__':main()
