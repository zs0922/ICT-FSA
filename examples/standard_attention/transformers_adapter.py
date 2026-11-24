"""Pinned Transformers 4.51.3 attention dispatch; explicit FP16/FTZ policy.

Model owns projection, normalization, RoPE and DynamicCache. This adapter receives
post-RoPE Q/K and full KV. Only dense causal inference is accepted. No fallback.
"""
import math
import uuid
import torch

class TransformersAttentionAdapter:
    def __init__(self, model, backend, *, numeric_policy):
        import transformers
        if transformers.__version__!='4.51.3':raise ValueError('requires Transformers 4.51.3')
        if numeric_policy!='fp16-qk-fp32-v-flush-subnormals':
            raise ValueError('explicit fp16-qk-fp32-v-flush-subnormals policy required')
        if model.config.model_type not in ('llama','qwen3','qwen2'):
            raise ValueError('only audited llama/qwen3/qwen2 dispatch supported')
        if model.training:raise ValueError('eval mode required')
        self.model,self.backend=model,backend
        self.allowed={id(m) for m in model.modules() if hasattr(m,'q_proj') and hasattr(m,'k_proj')}
        self.name='fsa_sa01_'+uuid.uuid4().hex
        self.records=[];self.poisoned=False;self.active=False
        self.configs={id(m.config):m.config for m in model.modules() if hasattr(m,'config')}
    def __enter__(self):
        from transformers.modeling_utils import ALL_ATTENTION_FUNCTIONS
        if self.active:raise RuntimeError('already installed')
        self.previous={key:c._attn_implementation for key,c in self.configs.items()}
        ALL_ATTENTION_FUNCTIONS[self.name]=self
        for c in self.configs.values():c._attn_implementation=self.name
        self.active=True
        return self
    def __exit__(self,*exc):
        from transformers.modeling_utils import ALL_ATTENTION_FUNCTIONS
        for key,c in self.configs.items():c._attn_implementation=self.previous[key]
        del ALL_ATTENTION_FUNCTIONS[self.name];self.active=False
    def __call__(self,module,query,key,value,attention_mask,*,scaling,dropout=0.,**kwargs):
        if not self.active or self.poisoned:raise RuntimeError('adapter inactive/poisoned')
        try:
            if id(module) not in self.allowed or module.training or torch.is_grad_enabled():
                raise ValueError('owned eval model under no_grad/inference_mode required')
            if dropout!=0 or kwargs.get('sliding_window') is not None or kwargs.get('output_attentions',False):
                raise ValueError('dropout/window/attention weights unsupported')
            if any(x.device.type!='cpu' or x.ndim!=4 for x in (query,key,value)):
                raise ValueError('CPU BHLD required')
            b,h,l,d=query.shape;n=key.shape[2];start=n-l
            if start<0 or d not in (16,64,128) or not math.isclose(scaling,d**-.5,rel_tol=1e-12):
                raise ValueError('unsupported positions/dimension/scale')
            if attention_mask is None or attention_mask.ndim!=4 or attention_mask.shape[:3]!=(b,1,l) or attention_mask.shape[-1]<n:
                raise ValueError('explicit dense causal mask required')
            mask=attention_mask[...,:n]
            expected=torch.arange(n)[None,:]<=start+torch.arange(l)[:,None]
            expected=expected[None,None].expand(b,1,l,n)
            if not mask.is_floating_point():raise ValueError('additive floating mask required')
            blocked=(mask<=torch.finfo(mask.dtype).min/2)
            if not torch.equal(blocked,~expected) or not torch.all(mask[expected]==0):
                raise ValueError('padding/arbitrary mask/position layout unsupported')
            converted=[];flushed=[]
            for x,dtype in ((query,torch.float16),(key,torch.float16),(value,torch.float32)):
                y=x.detach().to(dtype)
                if not torch.isfinite(y).all():raise ValueError('quantization overflow/nonfinite input')
                tiny=(y!=0)&(y.abs()<torch.finfo(dtype).tiny)
                flushed.append(int(tiny.sum()))
                converted.append(y.masked_fill(tiny,0))
            result,trace=self.backend.grouped_attention(*converted,query_start=start,causal=True)
            self.records.append({'layer':module.layer_idx,'query_length':l,'kv_length':n,
                'query_start':start,'flushed_qkv':flushed,'backend':trace})
            return result.transpose(1,2).contiguous().to(query.dtype),None
        except BaseException:
            # HF cache may already have appended before dispatch. Do not retry
            # with that cache; no hardware or model-cache rollback is claimed.
            self.poisoned=True
            raise
