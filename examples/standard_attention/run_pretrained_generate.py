"""Pinned EOS-aware generate() check; separate from fixed-token performance baseline."""
import argparse,hashlib,json,time
from pathlib import Path
import torch,transformers
from transformers import AutoTokenizer,AutoModelForCausalLM
from standard_generate import generate
from generation_reference import native_consistency,validate_reference
from run_pretrained_emulation import MODELS,validate_snapshot,prompt_tokens
from run_pretrained_fpga import validate_inputs,summarize_calls
from backend import AttentionBackend
from transformers_adapter import TransformersAttentionAdapter


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def retain_and_close(out,saved,calls,summary,transport,primary_error=None):
    """Try each artifact and close even if storage fails; preserve primary error.

    Closing the transport is not device cancellation or workspace quiescence.
    """
    errors=[]
    if saved:
        try:torch.save(saved,out/'logits.pt')
        except BaseException as exc:errors.append(('logits',exc))
    try:(out/'calls.json').write_text(json.dumps(calls,indent=2)+'\n')
    except BaseException as exc:errors.append(('calls',exc))
    if transport is not None:
        try:transport.close()
        except BaseException as exc:errors.append(('transport close',exc))
    if errors:
        summary.update(status='failed',artifact_or_close_errors=[f'{label}: {exc!r}' for label,exc in errors])
        if summary.get('device_access_possible'):summary['workspace_reusable']=False
    try:(out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    except BaseException as exc:errors.append(('summary',exc))
    if errors:
        error=primary_error if primary_error is not None else errors[0][1]
        for label,exc in errors:error.add_note(f'{label} retention/cleanup failed: {exc!r}')
        if primary_error is None:raise error

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',choices=MODELS,required=True);p.add_argument('--mode',choices=('software','fpga'),required=True)
    p.add_argument('--snapshot',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--prompt',default='What is the capital of France? Answer briefly.')
    p.add_argument('--chat-template',action='store_true');p.add_argument('--causal-prefix',action='store_true')
    p.add_argument('--max-new-tokens',type=int,default=16);p.add_argument('--threads',type=int,default=4)
    p.add_argument('--bitstream',type=Path);p.add_argument('--confirm-loaded-bit-sha256')
    p.add_argument('--exclusive-device-and-workspace',action='store_true')
    p.add_argument('--device');p.add_argument('--bdf');p.add_argument('--mmio-module',type=Path)
    p.add_argument('--reference-result',type=Path,help='validated software result; required before FPGA access')
    a=p.parse_args()
    if transformers.__version__!='4.51.3':raise ValueError('requires Transformers4.51.3')
    if a.max_new_tokens<1 or a.threads<1:raise ValueError('positive token/thread limits required')
    if a.mode=='fpga':
        if any(x is None for x in (a.bitstream,a.confirm_loaded_bit_sha256,a.device,a.bdf,a.mmio_module,a.reference_result)):
            raise ValueError('explicit image/device/BDF/MMIO/reference-result arguments required')
        files=validate_inputs(a.snapshot,a.bitstream,a.confirm_loaded_bit_sha256,a.exclusive_device_and_workspace,a.model)
        lock=json.loads(Path(__file__).with_name(MODELS[a.model][0]).read_text())
    else:lock,files=validate_snapshot(a.snapshot,a.model)
    a.out.mkdir(parents=True,exist_ok=False)
    torch.set_num_threads(a.threads);torch.manual_seed(42)
    names=('run_pretrained_generate.py','standard_generate.py','generation_reference.py','test_backend.py','run_pretrained_emulation.py',
        'run_pretrained_fpga.py','backend.py','transformers_adapter.py','xdma_transport.py',
        'mmio.py','descriptor.py','qk_layout.py','value_layout.py','output_layout.py',MODELS[a.model][0])
    provenance=dict(model=a.model,repo=lock['repo'],revision=lock['revision'],model_files=files,
        mode=a.mode,torch=torch.__version__,transformers=transformers.__version__,threads=a.threads,
        model_dtype='float32',native_attention='eager',rng_seed=42,
        cpu_execution=dict(intraop_threads=torch.get_num_threads(),interop_threads=torch.get_num_interop_threads(),
            matmul_precision=torch.get_float32_matmul_precision(),mkldnn_enabled=torch.backends.mkldnn.enabled,
            deterministic_algorithms=torch.are_deterministic_algorithms_enabled(),cpu_capability=torch.backends.cpu.get_cpu_capability()),
        prompt=a.prompt,chat_template=a.chat_template,chat_template_date='26 Jul 2024' if a.chat_template else None,
        reference_result=str(a.reference_result.resolve()) if a.reference_result else None,
        causal_prefix=a.causal_prefix,numeric_policy='fp16-qk-fp32-v-flush-subnormals',max_new_tokens=a.max_new_tokens,
        device=a.device,bdf=a.bdf,workspace=[0,24576],loaded_image_authenticated=False,
        bitstream_sha256_operator_confirmed=a.confirm_loaded_bit_sha256,
        source_hashes={n:sha(Path(__file__).with_name(n)) for n in names},
        mmio_module_sha256=sha(a.mmio_module) if a.mmio_module else None)
    (a.out/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    transport=None;backend=None;adapter=None;summary=dict(status='running',device_access_possible=False)
    (a.out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    saved={};primary_error=None
    try:
        tokenizer=AutoTokenizer.from_pretrained(a.snapshot,local_files_only=True)
        model=AutoModelForCausalLM.from_pretrained(a.snapshot,local_files_only=True,
            torch_dtype=torch.float32,attn_implementation='eager').eval()
        tokens=prompt_tokens(tokenizer,a.prompt,chat_template=a.chat_template)
        begin=time.perf_counter();native=generate(model,tokens,max_new_tokens=a.max_new_tokens)
        native_seconds=time.perf_counter()-begin;saved['native']=native.pop('logits')
        summary.update(phase='native_complete',native=native,prompt_token_ids=tokens.tolist())
        (a.out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
        begin=time.perf_counter();repeat=generate(model,tokens,max_new_tokens=a.max_new_tokens)
        summary['native_repeat_api_wall_seconds']=time.perf_counter()-begin
        saved['native_repeat']=repeat.pop('logits');summary['native_repeat']=repeat
        consistency=native_consistency(native,repeat,saved['native'],saved['native_repeat'])
        summary.update(native_repeat_check=consistency,native_repeat_consistent=consistency['passed'])
        if not consistency['passed']:raise RuntimeError('native CPU repeat mismatch; no device access')
        if a.reference_result:
            summary['reference_check']=validate_reference(a.reference_result,provenance,native,saved['native'],tokens.tolist())
        summary['phase']='native_checks_passed'
        (a.out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
        if a.mode=='software':
            from test_backend import EmulatedTransport
            transport=EmulatedTransport()
        else:
            from xdma_transport import XDMATransport
            summary['device_access_possible']=True
            (a.out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
            transport=XDMATransport(device=a.device,bdf=a.bdf,mmio_module=a.mmio_module,workspace_base=0,workspace_limit=24576)
        backend=AttentionBackend(transport,workspace_base=0,workspace_limit=24576,causal_prefix=a.causal_prefix)
        adapter=TransformersAttentionAdapter(model,backend,numeric_policy=provenance['numeric_policy'])
        summary['phase']='backend_generate'
        (a.out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
        begin=time.perf_counter()
        with adapter:actual=generate(model,tokens,max_new_tokens=a.max_new_tokens)
        actual_seconds=time.perf_counter()-begin;saved['backend']=actual.pop('logits')
        expected=model.config.num_hidden_layers*len(actual['token_ids'])
        if len(adapter.records)!=expected:raise RuntimeError('missing generate() attention dispatches')
        if a.mode=='fpga':accounting=summarize_calls(adapter.records,expected)
        else:
            if any(r['backend']['execution']!='software-protocol-emulation' or
                   r['backend']['submitted_tiles']!=r['backend']['completed_tiles'] for r in adapter.records):
                raise RuntimeError('invalid software protocol evidence')
            accounting=dict(attention_dispatches=expected,
                completed_tiles=sum(r['backend']['completed_tiles'] for r in adapter.records),fpga_calls=0)
        same=actual['token_ids']==native['token_ids']
        metrics=[]
        if same:
            for x,y in zip(saved['native'],saved['backend']):
                error=(x-y).abs();metrics.append(dict(max_abs=float(error.max()),mean_abs=float(error.mean())))
        summary.update(status='completed_numerical_measurement',native=native,backend=actual,
            prompt_token_ids=tokens.tolist(),native_text=tokenizer.decode(native['token_ids']),
            backend_text=tokenizer.decode(actual['token_ids']),token_ids_match=same,
            same_context_logit_metrics=metrics,accounting=accounting,
            api_wall_seconds=dict(native=native_seconds,backend=actual_seconds),
            timing_scope='checked generation helper including configuration and retained-logit validation; excludes load/tokenization; single numerical run, not performance',
            hardware_execution_seconds=None)
        if not same:raise RuntimeError('generation token divergence; preserve evidence and stop')
    except BaseException as exc:
        primary_error=exc
        summary.update(status='failed',error=repr(exc),workspace_reusable=False if summary['device_access_possible'] else None)
        if backend is not None:summary['backend_failure_state']=dict(poisoned=backend.poisoned,port_poisoned=backend.port.poisoned,inflight=repr(backend.port.inflight))
        raise
    finally:
        retain_and_close(a.out,saved,adapter.records if adapter else [],summary,
                         transport if a.mode=='fpga' else None,primary_error)
    print(json.dumps(summary,indent=2),flush=True)

if __name__=='__main__':main()
