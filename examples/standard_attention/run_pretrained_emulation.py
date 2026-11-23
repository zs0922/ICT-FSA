"""Pinned Qwen3 pretrained comparison using software SA01 protocol emulation.

Never accesses FPGA. Native CPU vs host/backend emulation timings are not FPGA
performance. No hidden fallback: adapter exceptions terminate the run.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time
import torch
import transformers
from transformers import AutoTokenizer,AutoModelForCausalLM
from backend import AttentionBackend
from test_backend import EmulatedTransport
from transformers_adapter import TransformersAttentionAdapter

REVISION='c1899de289a04d12100db370d81485cdf75e47ca'

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--snapshot',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--prompt',default='The capital of France is')
    p.add_argument('--new-tokens',type=int,default=4)
    p.add_argument('--threads',type=int,default=4)
    a=p.parse_args()
    if a.new_tokens<1 or a.threads<1:raise ValueError('positive tokens/threads required')
    if a.snapshot.name!=REVISION:raise ValueError('expected pinned snapshot directory')
    a.out.mkdir(parents=True,exist_ok=False)
    config=json.loads((a.snapshot/'config.json').read_text())
    expected={'model_type':'qwen3','num_hidden_layers':28,'num_attention_heads':16,
              'num_key_value_heads':8,'head_dim':128}
    if any(config.get(k)!=v for k,v in expected.items()):
        raise ValueError('snapshot config differs from pinned Qwen3 target')
    torch.set_num_threads(a.threads)
    torch.manual_seed(42)
    files={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(a.snapshot.iterdir()) if f.is_file()}
    weights=list(a.snapshot.glob('*.safetensors'))
    if not weights:raise ValueError('no completed model weight file')
    for weight in weights:
        blob=weight.resolve().name
        if len(blob)!=64 or files[weight.name]!=blob:
            raise ValueError('weight SHA256 does not match immutable hub blob identity')
    provenance={'repo':'Qwen/Qwen3-0.6B','revision':REVISION,'files':files,
        'torch':torch.__version__,'transformers':transformers.__version__,
        'threads':a.threads,'model_dtype':'float32','fpga_calls':0,
        'mode':'software-SA01-protocol-emulation','prompt':a.prompt}
    (a.out/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    tokenizer=AutoTokenizer.from_pretrained(a.snapshot,local_files_only=True)
    model=AutoModelForCausalLM.from_pretrained(a.snapshot,local_files_only=True,
                                             torch_dtype=torch.float32,attn_implementation='eager').eval()
    tokens=tokenizer(a.prompt,return_tensors='pt')['input_ids']
    if tokens.shape[1]==0:raise ValueError('empty token input')
    def run(forced=None):
        cache=None;current=tokens;ids=[];logits=[];durations=[]
        with torch.inference_mode():
            for step in range(a.new_tokens):
                begin=time.perf_counter()
                output=model(current,past_key_values=cache,use_cache=True)
                durations.append(time.perf_counter()-begin)
                last=output.logits[:,-1,:].detach().clone()
                chosen=last.argmax(-1).item()
                ids.append(chosen);logits.append(last)
                nextid=chosen if forced is None else forced[step]
                current=torch.tensor([[nextid]])
                cache=output.past_key_values
        return ids,logits,durations
    native_ids,native_logits,native_times=run()
    t=EmulatedTransport();backend=AttentionBackend(t,workspace_base=0,workspace_limit=24576)
    adapter=TransformersAttentionAdapter(model,backend,numeric_policy='fp16-qk-fp32-v-flush-subnormals')
    with adapter:actual_ids,actual_logits,actual_times=run(forced=native_ids)
    metrics=[]
    for ref,out in zip(native_logits,actual_logits):
        diff=(ref-out).abs()
        metrics.append({'max_abs':float(diff.max()),'mean_abs':float(diff.mean()),
                        'rms':float(torch.sqrt((diff*diff).mean())),
                        'argmax_match':bool(ref.argmax(-1).item()==out.argmax(-1).item())})
    expected=model.config.num_hidden_layers*a.new_tokens
    if len(adapter.records)!=expected:raise RuntimeError('missing attention dispatches')
    # Independently generate without teacher forcing, with a new software cache.
    t2=EmulatedTransport();b2=AttentionBackend(t2,workspace_base=0,workspace_limit=24576)
    ad2=TransformersAttentionAdapter(model,b2,numeric_policy='fp16-qk-fp32-v-flush-subnormals')
    with ad2:free_ids,free_logits,free_times=run()
    summary={**provenance,'prompt_token_ids':tokens.tolist(),'new_tokens':a.new_tokens,
        'native_token_ids':native_ids,'emulated_teacher_forced_argmax':actual_ids,'emulated_free_token_ids':free_ids,
        'native_text':tokenizer.decode(native_ids),'emulated_free_text':tokenizer.decode(free_ids),
        'native_call_seconds':native_times,'emulated_teacher_forced_seconds':actual_times,
        'emulated_free_seconds':free_times,'logit_metrics_same_context':metrics,
        'teacher_forced_attention_calls':len(adapter.records),'free_attention_calls':len(ad2.records),
        'teacher_forced_completed_tiles':sum(r['backend']['completed_tiles'] for r in adapter.records),
        'flushed_qkv_teacher_forced':[sum(r['flushed_qkv'][i] for r in adapter.records) for i in range(3)],
        'acceptance':'measurement only; no hardware/PWL or general model-quality acceptance'}
    torch.save({'native_logits':native_logits,'teacher_forced_logits':actual_logits,'free_logits':free_logits},a.out/'logits.pt')
    (a.out/'calls.json').write_text(json.dumps({'teacher_forced':adapter.records,'free':ad2.records},indent=2)+'\n')
    (a.out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2),flush=True)

if __name__=='__main__':main()
