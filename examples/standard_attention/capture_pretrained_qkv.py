"""Capture selected or all real Qwen heads across short prefill/decode for RTL replay."""
import argparse,json,hashlib,math
from pathlib import Path
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from backend import AttentionBackend
from test_backend import EmulatedTransport
from transformers_adapter import TransformersAttentionAdapter

p=argparse.ArgumentParser();p.add_argument('--snapshot',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--steps',type=int,default=1);p.add_argument('--all-heads',action='store_true');a=p.parse_args()
if not 1<=a.steps<=12:raise ValueError('short-capture steps must be 1..12')
if a.snapshot.name!='c1899de289a04d12100db370d81485cdf75e47ca':raise ValueError('wrong snapshot')
lock=json.loads(Path(__file__).with_name('qwen3_snapshot.json').read_text())
from run_pretrained_fpga import sha256
files={p.name:sha256(p) for p in a.snapshot.iterdir() if p.is_file()}
if files!=lock['files']:raise ValueError('pinned snapshot hashes differ')
a.out.mkdir(parents=True,exist_ok=False);torch.set_num_threads(4)
backend=AttentionBackend(EmulatedTransport(),workspace_base=0,workspace_limit=24576)
original=backend.grouped_attention
records=[]
def capture(q,k,v,**kwargs):
    assert q.shape[0]==1 and k.shape[2]<=16 and q.shape[2]<=16
    start=kwargs['query_start'];ql=q.shape[2];kl=k.shape[2]
    assert start==kl-ql and kwargs['causal']
    scores=q.float()@k.float().repeat_interleave(q.shape[1]//k.shape[1],1).transpose(-1,-2)/math.sqrt(q.shape[-1])
    keep=torch.arange(kl)[None,:]<=start+torch.arange(ql)[:,None]
    ranges=scores.masked_fill(~keep,-torch.inf).amax(-1)-scores.masked_fill(~keep,torch.inf).amin(-1)
    heads=range(q.shape[1]) if a.all_heads else [int(ranges.amax(-1).argmax())]
    for head in heads:
        kh=head//(q.shape[1]//k.shape[1]);index=len(records)
        folder=a.out/f'case{index:02d}';folder.mkdir()
        hashes={}
        for name,x in (('q',q[0,head]),('k',k[0,kh]),('v',v[0,kh])):
            padded=torch.zeros(16,x.shape[-1],dtype=torch.float32);padded[:len(x)]=x.float()
            data=padded.numpy().astype('<f4').tobytes();(folder/(name+'_input.bin')).write_bytes(data)
            hashes[name]=hashlib.sha256(data).hexdigest()
        records.append({'step':step,'layer':len(adapter.records)%28,'query_head':head,'kv_head':kh,
                        'head_dim':q.shape[-1],'query_base':start,'query_end':start+ql,'kv_length':kl,
                        'max_visible_score_range':float(ranges[0,head].max()),
                        'q_abs_max':float(q.abs().max()),'k_abs_max':float(k.abs().max()),'v_abs_max':float(v.abs().max()),'hashes':hashes})
    return original(q,k,v,**kwargs)
backend.grouped_attention=capture
model=AutoModelForCausalLM.from_pretrained(a.snapshot,local_files_only=True,torch_dtype=torch.float32,attn_implementation='eager').eval()
tokenizer=AutoTokenizer.from_pretrained(a.snapshot,local_files_only=True)
tokens=tokenizer('The capital of France is',return_tensors='pt')['input_ids']
adapter=TransformersAttentionAdapter(model,backend,numeric_policy='fp16-qk-fp32-v-flush-subnormals')
cache=None;current=tokens;generated=[]
with adapter,torch.inference_mode():
    for step in range(a.steps):
        result=model(current,past_key_values=cache,use_cache=True)
        current=result.logits[:,-1,:].argmax(-1,keepdim=True)
        generated.append(int(current.item()));cache=result.past_key_values
assert len(records)==28*a.steps*(16 if a.all_heads else 1)
(a.out/'manifest.json').write_text(json.dumps({'revision':a.snapshot.name,'prompt_token_ids':tokens.tolist(),'policy':'post-RoPE FP16 QK FTZ, FP32 V; CPU-emulated preceding layers','fpga_calls':0,'model_files':files,'steps':a.steps,'all_heads':a.all_heads,'generated_ids':generated,'cases':records},indent=2)+'\n')
print('PASS: captured',len(records),'layer/head/step cases; maximum visible score range',max(x['max_visible_score_range'] for x in records))
