"""Strict native generate reference gates; read-only, no device access or tolerance."""
import hashlib,json
from pathlib import Path
import torch

FIELDS=('model','repo','revision','model_files','torch','transformers','threads','prompt',
        'chat_template','chat_template_date','numeric_policy','max_new_tokens',
        'model_dtype','native_attention','rng_seed','cpu_execution')
SOURCES=('standard_generate.py','run_pretrained_emulation.py','generation_reference.py','test_backend.py','backend.py','transformers_adapter.py',
         'qk_layout.py','value_layout.py','output_layout.py','descriptor.py','mmio.py')


def native_consistency(first,second,a,b):
    metadata=('token_ids','stop_reason','eos_token_ids','max_new_tokens','input_tokens','attention_mask_explicit')
    same_metadata=all(k in first and first[k]==second.get(k) for k in metadata)
    count=len(first.get('token_ids',[]))
    lengths_ok=count>0 and len(a)==len(b)==count
    equal=[];deltas=[]
    for x,y in zip(a,b):
        valid=(isinstance(x,torch.Tensor) and isinstance(y,torch.Tensor) and
               x.dtype==y.dtype==torch.float32 and x.shape==y.shape and
               x.ndim==2 and x.shape[0]==1 and x.shape[1]>0 and
               x.device.type==y.device.type=='cpu' and torch.isfinite(x).all() and torch.isfinite(y).all())
        equal.append(bool(valid and torch.equal(x,y)))
        deltas.append(float((x-y).abs().max()) if valid else None)
    return dict(passed=bool(same_metadata and lengths_ok and all(equal)),
                metadata_equal=same_metadata,lengths_equal=lengths_ok,
                logits_bitwise_equal=equal,max_abs_per_step=deltas)


def validate_reference(root,provenance,native,logits,prompt_ids):
    root=Path(root)
    p=json.loads((root/'provenance.json').read_text());s=json.loads((root/'summary.json').read_text())
    if p.get('mode')!='software' or s.get('device_access_possible') is not False:
        raise ValueError('native reference must be a zero-device software result')
    if s.get('status')!='completed_numerical_measurement' or s.get('native_repeat_consistent') is not True:
        raise ValueError('reference lacks completed repeated native validation')
    if s.get('token_ids_match') is not True or s.get('accounting',{}).get('fpga_calls')!=0:
        raise ValueError('reference lacks matching software backend evidence')
    for key in FIELDS:
        if key not in provenance or p.get(key)!=provenance[key]:raise ValueError('reference provenance mismatch: '+key)
    for key in SOURCES:
        if key not in p['source_hashes'] or p['source_hashes'][key]!=provenance['source_hashes'].get(key):
            raise ValueError('reference arithmetic/tokenization source mismatch: '+key)
    if s.get('prompt_token_ids')!=prompt_ids:raise ValueError('reference input token IDs differ')
    saved=torch.load(root/'logits.pt',weights_only=True,map_location='cpu')
    repeat=native_consistency(s['native'],s['native_repeat'],saved['native'],saved['native_repeat'])
    if not repeat['passed']:raise ValueError('reference saved native repeats disagree')
    match=native_consistency(native,s['native'],logits,saved['native'])
    if not match['passed']:raise ValueError('native reference drift; no device access: '+json.dumps(match))
    return dict(status='native_reference_bitwise_match',result=str(root.resolve()),
                files={name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in
                       ('provenance.json','summary.json','logits.pt')})
