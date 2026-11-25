"""Explicit pinned-model experimental board run; never programs, resets, retries or falls back.

--confirm-loaded-bit-sha256 is an operator assertion, not device authentication.
SA01 capability/version/idle checks are mandatory before the first DMA write.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM
from backend import AttentionBackend
from transformers_adapter import TransformersAttentionAdapter
from xdma_transport import XDMATransport
from run_pretrained_emulation import MODELS, prompt_tokens


def sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def validate_inputs(snapshot, bitstream, confirmed_hash, exclusive, model_name="qwen3"):
    if not exclusive:raise ValueError('explicit exclusive device/workspace ownership required')
    lock_name,expected=MODELS[model_name]
    lock=json.loads(Path(__file__).with_name(lock_name).read_text())
    if snapshot.name!=lock['revision']:raise ValueError('expected pinned model snapshot')
    config=json.loads((snapshot/'config.json').read_text())
    if any(config.get(k)!=v for k,v in expected.items()):raise ValueError('pinned model config mismatch')
    if len(confirmed_hash)!=64 or sha256(bitstream)!=confirmed_hash:
        raise ValueError('bitstream hash differs from operator-confirmed loaded image')
    files={p.name:sha256(p) for p in sorted(snapshot.iterdir()) if p.is_file()}
    if files!=lock['files']:
        raise ValueError('pinned model/config/tokenizer file set or SHA256 mismatch')
    return files


def trajectory(model,tokens,count,forced=None,*,measurement=None):
    if count < 1:raise ValueError('positive generation count required')
    if forced is not None and len(forced)!=count:raise ValueError('forced trajectory length mismatch')
    if measurement is not None and measurement:raise ValueError('measurement must be empty')
    cache=None;current=tokens;ids=[];logits=[];seconds=[];selected_at=[]
    request_start=time.perf_counter()
    with torch.inference_mode():
        for step in range(count):
            start=time.perf_counter();out=model(current,past_key_values=cache,use_cache=True)
            seconds.append(time.perf_counter()-start)
            last=out.logits[:,-1,:].detach().clone()
            chosen=int(last.argmax(-1));ids.append(chosen);logits.append(last)
            selected_at.append(time.perf_counter())
            current=torch.tensor([[chosen if forced is None else forced[step]]])
            cache=out.past_key_values
    if measurement is not None:
        elapsed=selected_at[-1]-request_start
        measurement.update({
            'scope':'tokenized input to final greedy token selection; excludes model load/tokenization/text decoding',
            'generated_tokens':count,'request_seconds':elapsed,
            'ttft_seconds':selected_at[0]-request_start,
            'inter_token_seconds':[b-a for a,b in zip(selected_at,selected_at[1:])],
            'generated_tokens_per_second':count/elapsed if elapsed>0 else None,
            'teacher_forced':forced is not None,
            'hardware_execution_seconds':None,
            'fair_benchmark':False,
        })
    return ids,logits,seconds


def summarize_calls(records,expected):
    if len(records)!=expected:raise RuntimeError('missing attention dispatches')
    counters={k:0 for k in ('submitted_tiles','completed_tiles','uploaded_bytes','downloaded_bytes')}
    timings={k:0. for k in ('prepare_seconds','upload_seconds','control_submit_seconds',
                           'control_wait_seconds','download_seconds','total_seconds')}
    for r in records:
        b=r['backend']
        if b['execution']!='xdma-sa01-unverified-image':raise RuntimeError('non-XDMA execution; no fallback allowed')
        if b['submitted_tiles']!=b['completed_tiles']:raise RuntimeError('incomplete FPGA jobs')
        for k in counters:counters[k]+=b[k]
        for h in b['head_traces']:
            for k in timings:timings[k]+=h['timing'][k]
    return {'attention_dispatches':len(records),**counters,'head_timing_seconds':timings,
            'hardware_execution_seconds':None,
            'timing_note':'control wait includes polling and host latency; not a hardware cycle counter'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',choices=MODELS,default='qwen3')
    p.add_argument('--snapshot',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--bitstream',type=Path,required=True)
    p.add_argument('--confirm-loaded-bit-sha256',required=True)
    p.add_argument('--exclusive-device-and-workspace',action='store_true')
    p.add_argument('--device',required=True);p.add_argument('--bdf',required=True)
    p.add_argument('--mmio-module',type=Path,required=True)
    p.add_argument('--workspace-base',type=lambda s:int(s,0),required=True)
    p.add_argument('--prompt',default='The capital of France is')
    p.add_argument('--chat-template',action='store_true',help='pinned tokenizer user-message template with generation prompt')
    p.add_argument('--new-tokens',type=int,default=4);p.add_argument('--threads',type=int,default=4)
    p.add_argument('--benchmark-pairs',type=int,default=0,help='optional repeated protocol, minimum 10 measured pairs; expensive')
    p.add_argument('--benchmark-warmups',type=int,default=3)
    p.add_argument('--dry-run',action='store_true',help='validate inputs/load CPU model; never open device')
    p.add_argument('--native-shadow-library',type=Path,help='explicit opt-in native descriptor shadow helper')
    p.add_argument('--causal-prefix',action='store_true',help='experimental visible-prefix schedule; not the frozen full-grid baseline')
    a=p.parse_args()
    if a.new_tokens<1 or a.threads<1:raise ValueError('positive tokens/threads required')
    if a.benchmark_pairs<0 or (a.benchmark_pairs and (a.benchmark_pairs<10 or a.benchmark_warmups<3)):
        raise ValueError('benchmark requires >=10 pairs and >=3 warmups')
    import transformers
    if transformers.__version__!='4.51.3':raise ValueError('requires Transformers 4.51.3')
    files=validate_inputs(a.snapshot,a.bitstream,a.confirm_loaded_bit_sha256,a.exclusive_device_and_workspace,a.model)
    if a.workspace_base<0 or a.workspace_base%32 or a.workspace_base+24576>256*1024*1024:
        raise ValueError('invalid exclusive workspace')
    if not a.mmio_module.is_file():raise ValueError('missing explicit MMIO module')
    a.out.mkdir(parents=True,exist_ok=False)
    torch.set_num_threads(a.threads);torch.manual_seed(42)
    import transformers
    model_lock=json.loads(Path(__file__).with_name(MODELS[a.model][0]).read_text())
    provenance={'model':a.model,'repo':model_lock['repo'],'revision':model_lock['revision'],'model_files':files,'torch':torch.__version__,
        'transformers':transformers.__version__,'threads':a.threads,'prompt':a.prompt,'chat_template':a.chat_template,
        'chat_template_date':'26 Jul 2024' if a.chat_template else None,
        'bitstream_sha256_operator_confirmed':a.confirm_loaded_bit_sha256,
        'loaded_image_authenticated':False,'device':a.device,'bdf':a.bdf,
        'workspace':[a.workspace_base,a.workspace_base+24576],
        'numeric_policy':'fp16-qk-fp32-v-flush-subnormals','dry_run':a.dry_run,'causal_prefix':a.causal_prefix,
        'benchmark_pairs':a.benchmark_pairs,'benchmark_warmups':a.benchmark_warmups,
        'source_hashes':{name:sha256(Path(__file__).with_name(name)) for name in
            ('run_pretrained_fpga.py','benchmark_requests.py','run_pretrained_emulation.py',MODELS[a.model][0],'backend.py','transformers_adapter.py',
             'xdma_transport.py','mmio.py','descriptor.py','qk_layout.py','value_layout.py','output_layout.py')},
        'mmio_module_sha256':sha256(a.mmio_module),
        'native_shadow_library':str(a.native_shadow_library.resolve()) if a.native_shadow_library else None,
        'native_shadow_sha256':sha256(a.native_shadow_library) if a.native_shadow_library else None,
        'native_shadow_sources':{n:sha256(Path(__file__).with_name(n)) for n in ('native_shadow.py','native_shadow.c')} if a.native_shadow_library else None}
    (a.out/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    tokenizer=AutoTokenizer.from_pretrained(a.snapshot,local_files_only=True)
    model=AutoModelForCausalLM.from_pretrained(a.snapshot,local_files_only=True,
        torch_dtype=torch.float32,attn_implementation='eager').eval()
    tokens=prompt_tokens(tokenizer,a.prompt,chat_template=a.chat_template)
    if tokens.shape[1]==0:raise ValueError('empty prompt')
    if a.dry_run:
        (a.out/'summary.json').write_text(json.dumps({'status':'dry_run_complete','device_access':False,
            'fpga_calls':0,'loaded_image_authenticated':False},indent=2)+'\n')
        print('DRY RUN: model/artifact inputs validated; zero device access; no board acceptance');return
    transport=None;records={};summary={'status':'running','fpga_calls_confirmed':0}
    try:
        # Open once and retain the same workspace/session through both trajectories.
        transport=XDMATransport(device=a.device,bdf=a.bdf,mmio_module=a.mmio_module,
            workspace_base=a.workspace_base,workspace_limit=a.workspace_base+24576,native_shadow_library=a.native_shadow_library)
        backend=AttentionBackend(transport,workspace_base=a.workspace_base,workspace_limit=a.workspace_base+24576,causal_prefix=a.causal_prefix)
        benchmark=None
        if a.benchmark_pairs:
            from benchmark_requests import run_pairs
            def sample(use_fpga):
                measurement={}
                dispatch=[]
                try:
                    if use_fpga:
                        ad=TransformersAttentionAdapter(model,backend,numeric_policy=provenance['numeric_policy'])
                        dispatch=ad.records
                        with ad:ids,_,times=trajectory(model,tokens,a.new_tokens,measurement=measurement)
                        accounting=summarize_calls(dispatch,model.config.num_hidden_layers*a.new_tokens)
                    else:
                        ids,_,times=trajectory(model,tokens,a.new_tokens,measurement=measurement)
                        accounting={'attention_dispatches':0,'hardware_execution_seconds':None}
                except BaseException:
                    # Keep partial device evidence even when a request fails.
                    (a.out/'benchmark-failed-calls.json').write_text(json.dumps(dispatch,indent=2)+'\n')
                    raise
                return {'token_ids':ids,'request':measurement,'model_call_seconds':times,
                        'accounting':accounting,'calls':dispatch}
            benchmark=run_pairs(lambda:sample(False),lambda:sample(True),a.out/'benchmark',
                                warmups=a.benchmark_warmups,repetitions=a.benchmark_pairs)
        request_timings={k:{} for k in ('native','teacher_forced','free')}
        native_ids,native_logits,native_times=trajectory(model,tokens,a.new_tokens,measurement=request_timings['native'])
        adapter=TransformersAttentionAdapter(model,backend,numeric_policy=provenance['numeric_policy'])
        records['teacher_forced']=adapter.records
        with adapter:actual_ids,actual_logits,actual_times=trajectory(model,tokens,a.new_tokens,native_ids,measurement=request_timings['teacher_forced'])
        ad2=TransformersAttentionAdapter(model,backend,numeric_policy=provenance['numeric_policy'])
        records['free']=ad2.records
        with ad2:free_ids,free_logits,free_times=trajectory(model,tokens,a.new_tokens,measurement=request_timings['free'])
        metrics=[]
        for ref,out in zip(native_logits,actual_logits):
            diff=(ref-out).abs()
            metrics.append({'max_abs':float(diff.max()),'mean_abs':float(diff.mean()),
                            'argmax_match':bool(ref.argmax()==out.argmax())})
        expected=model.config.num_hidden_layers*a.new_tokens
        summary={'status':'completed_measurement','benchmark':benchmark,'request_timings':request_timings,'native_ids':native_ids,'teacher_forced_ids':actual_ids,
            'free_ids':free_ids,'native_text':tokenizer.decode(native_ids),'free_text':tokenizer.decode(free_ids),
            'native_model_call_seconds':native_times,'teacher_forced_model_call_seconds':actual_times,
            'free_model_call_seconds':free_times,'same_context_logit_metrics':metrics,
            'teacher_forced':summarize_calls(adapter.records,expected),'free':summarize_calls(ad2.records,expected),
            'prompt_token_ids':tokens.tolist(),'acceptance':'measurement, not model quality or speedup acceptance'}
        torch.save({'native':native_logits,'teacher_forced':actual_logits,'free':free_logits},a.out/'logits.pt')
    except BaseException as exc:
        summary={'status':'failed','error':repr(exc),'workspace_reusable':False,
                 'recovery':'retain reservation; no automatic retry/reset; establish hardware quiescence'}
        raise
    finally:
        (a.out/'calls.json').write_text(json.dumps(records,indent=2)+'\n')
        (a.out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
        if transport is not None:transport.close()
    print(json.dumps(summary,indent=2),flush=True)

if __name__=='__main__':main()
