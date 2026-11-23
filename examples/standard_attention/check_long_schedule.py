"""Exercise the host's full seq1024 tile schedule; software emulation only."""
import json
import time
import torch
from backend import AttentionBackend
from test_backend import EmulatedTransport

torch.set_num_threads(1);torch.manual_seed(1024)
t=EmulatedTransport();b=AttentionBackend(t,workspace_base=0,workspace_limit=24576)
k=torch.randint(-8,9,(1024,64)).half()/8
v=torch.randint(-8,9,(1024,64)).float()/8
records=[]
for length,start in ((1024,0),(1,1023),(17,1007)):
    q=torch.randint(-8,9,(length,64)).half()/8
    begin=time.perf_counter()
    output,trace=b.attention(q,k,v,query_start=start)
    elapsed=time.perf_counter()-begin
    mask=torch.arange(1024)[None,:]<=start+torch.arange(length)[:,None]
    ref=torch.nn.functional.scaled_dot_product_attention(q.float(),k.float(),v,attn_mask=mask)
    torch.testing.assert_close(output,ref,atol=2e-6,rtol=2e-5)
    count=((length+15)//16)*64
    assert trace['submitted_tiles']==trace['completed_tiles']==count
    records.append({'query_length':length,'kv_length':1024,'query_start':start,
        'max_abs':float((output-ref).abs().max()),'completed_tiles':count,
        'emulator_wall_seconds_not_fpga':elapsed,'fpga_calls':0})
print(json.dumps(records,indent=2))
print('PASS: long prefill/decode/chunk schedules across repeated contexts; software only')
