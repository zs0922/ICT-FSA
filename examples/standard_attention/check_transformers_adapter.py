"""Random-weight framework plumbing check; NOT pretrained/model quality acceptance."""
import json
import torch
from transformers import LlamaConfig,LlamaForCausalLM,Qwen3Config,Qwen3ForCausalLM,Qwen2Config,Qwen2ForCausalLM
from backend import AttentionBackend
from transformers_adapter import TransformersAttentionAdapter
from test_backend import EmulatedTransport

torch.set_num_threads(1);torch.manual_seed(42)
results=[]
for cls,cfg,d in ((LlamaForCausalLM,LlamaConfig,64),(Qwen3ForCausalLM,Qwen3Config,128),(Qwen2ForCausalLM,Qwen2Config,128)):
    config=cfg(vocab_size=101,hidden_size=2*d,intermediate_size=4*d,
        num_hidden_layers=2,num_attention_heads=2,num_key_value_heads=1,
        head_dim=d,max_position_embeddings=128,attention_dropout=0.)
    config._attn_implementation='eager'
    model=cls(config).eval()
    tokens=torch.tensor([[3,5,7,9,11]])
    with torch.inference_mode():
        reference=model(tokens,use_cache=True)
        next_token=torch.tensor([[13]])
        ref_decode=model(next_token,past_key_values=reference.past_key_values,use_cache=True)
    t=EmulatedTransport();backend=AttentionBackend(t,workspace_base=0,workspace_limit=24576)
    adapter=TransformersAttentionAdapter(model,backend,numeric_policy='fp16-qk-fp32-v-flush-subnormals')
    with adapter,torch.inference_mode():
        actual=model(tokens,use_cache=True)
        decoded=model(next_token,past_key_values=actual.past_key_values,use_cache=True)
    errors=[float((x-y).abs().max()) for x,y in ((reference.logits,actual.logits),(ref_decode.logits,decoded.logits))]
    assert max(errors)<0.01,errors # fixed before running, plumbing tolerance only
    assert len(adapter.records)==4
    assert [r['query_start'] for r in adapter.records]==[0,0,5,5]
    assert model.config._attn_implementation=='eager'
    results.append({'model_class':cls.__name__,'random_weights':True,'max_logit_abs_prefill_decode':errors,
        'attention_dispatches':len(adapter.records),'completed_tiles':sum(r['backend']['completed_tiles'] for r in adapter.records),
        'flushed_qkv': [sum(r['flushed_qkv'][i] for r in adapter.records) for i in range(3)],'fpga_calls':0})
print(json.dumps(results,indent=2))
print('PASS: random-weight Llama/Qwen3/Qwen2 prefill/decode dispatch through software SA01 emulator')
# Reject padded layouts explicitly, rather than silently interpreting them as
# dense causal positions. Use a new adapter because faults poison the session.
t=EmulatedTransport();backend=AttentionBackend(t,workspace_base=0,workspace_limit=24576)
adapter=TransformersAttentionAdapter(model,backend,numeric_policy='fp16-qk-fp32-v-flush-subnormals')
with adapter,torch.inference_mode():
    try:model(tokens,attention_mask=torch.tensor([[0,1,1,1,1]]),use_cache=True)
    except ValueError as e:assert 'padding/arbitrary mask' in str(e)
    else:raise AssertionError('padding was silently accepted')
assert t.starts==0 and adapter.poisoned
print('PASS: padded layout rejected before SA01 submission; adapter poisoned')

# Qwen2 windowed attention must never be silently mapped to full causal SA01.
model.config.use_sliding_window=True
model.config.sliding_window=2
model.config.max_window_layers=0
transport=EmulatedTransport()
backend=AttentionBackend(transport,workspace_base=0,workspace_limit=24576)
adapter=TransformersAttentionAdapter(model,backend,numeric_policy='fp16-qk-fp32-v-flush-subnormals')
with adapter,torch.inference_mode():
    try:model(tokens,use_cache=True)
    except ValueError as e:assert 'window' in str(e)
    else:raise AssertionError('windowed attention silently accepted')
assert transport.starts==0 and adapter.poisoned
print('PASS: Qwen2 sliding window rejected before SA01 submission')
