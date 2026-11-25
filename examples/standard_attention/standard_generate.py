"""Greedy Transformers generate() contract with explicit EOS and no model fallback."""
import torch
from transformers import GenerationConfig


def generate(model,tokens,*,max_new_tokens):
    if model.training:raise ValueError('eval model required')
    if type(max_new_tokens) is not int or max_new_tokens<=0:raise ValueError('positive integer output limit required')
    if (not isinstance(tokens,torch.Tensor) or tokens.device.type!='cpu' or
        tokens.dtype!=torch.long or tokens.ndim!=2 or tokens.shape[0]!=1 or tokens.shape[1]==0):
        raise ValueError('single nonempty CPU int64 input required')
    vocab=model.config.vocab_size
    if not ((tokens>=0)&(tokens<vocab)).all():raise ValueError('token outside vocabulary')
    eos=model.generation_config.eos_token_id
    eos=[eos] if type(eos) is int else eos
    if not isinstance(eos,(list,tuple)) or not eos or any(type(v) is not int or not 0<=v<vocab for v in eos):
        raise ValueError('explicit valid EOS IDs from pinned model required')
    pad=model.generation_config.pad_token_id
    if pad is None:pad=eos[0]
    config=GenerationConfig(max_new_tokens=max_new_tokens,do_sample=False,num_beams=1,
        use_cache=True,bos_token_id=model.config.bos_token_id,eos_token_id=list(eos),
        pad_token_id=pad,return_dict_in_generate=True,output_logits=True)
    with torch.inference_mode():
        # An EOS-valued pad ID must not mask valid EOT markers inside chat input.
        result=model.generate(input_ids=tokens,attention_mask=torch.ones_like(tokens),generation_config=config)
    if not torch.equal(result.sequences[:,:tokens.shape[1]],tokens):raise RuntimeError('generation changed input prefix')
    ids=result.sequences[0,tokens.shape[1]:].tolist()
    logits=[x.detach().cpu().clone() for x in result.logits]
    if not 1<=len(ids)<=max_new_tokens or len(logits)!=len(ids):raise RuntimeError('incomplete generation evidence')
    for x,token in zip(logits,ids):
        if x.shape!=(1,vocab) or not torch.isfinite(x).all() or int(x.argmax())!=token:
            raise RuntimeError('saved raw logits disagree with greedy selection')
    stops=[i for i,t in enumerate(ids) if t in eos]
    if stops and stops!=[len(ids)-1]:raise RuntimeError('generation continued beyond EOS')
    if not stops and len(ids)!=max_new_tokens:raise RuntimeError('unexplained early stop')
    return dict(token_ids=ids,logits=logits,stop_reason='eos' if stops else 'max_new_tokens',
                eos_token_ids=list(eos),max_new_tokens=max_new_tokens,
                input_tokens=int(tokens.shape[1]),attention_mask_explicit=True)
