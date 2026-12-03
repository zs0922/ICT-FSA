"""Explicit-device MET1 diagnosis, fixed inputs and cold/warm/repeated windows."""
import argparse,json,subprocess,hashlib
from pathlib import Path
import torch
from backend import AttentionBackend
from xdma_transport import XDMATransport
from device_metrics import DeviceMetrics
from p1_host_measurement import PollObserver,measure_request
from run_board_attention import reference,check_result

def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--device',required=True);p.add_argument('--bdf',required=True);p.add_argument('--bit',type=Path,required=True);p.add_argument('--confirmed-sha',required=True);p.add_argument('--exclusive',action='store_true');p.add_argument('--native',type=Path);a=p.parse_args()
 if not a.exclusive:raise ValueError('exclusive device required')
 if hashlib.sha256(a.bit.read_bytes()).hexdigest()!=a.confirmed_sha:raise ValueError('bit hash mismatch')
 a.out.mkdir(exist_ok=False,parents=True)
 root=Path(__file__).resolve().parents[2];torch.set_num_threads(1)
 provenance=dict(source_commit=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip(),bitstream_sha256=a.confirmed_sha,device=a.device,bdf=a.bdf,precision='Q/K fp16 V/O fp32; exact binary fraction inputs',numerical_contract='FP64 softmax reference; mixed error <=0.002',clock_source='routed MET1 DUT150MHz; user-confirmed image',causal=True)
 (a.out/'manifest.json').write_text(json.dumps(dict(**provenance,script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),torch=torch.__version__,threads=1,schedule='causal_prefix=False; default poll=100us',native=str(a.native),native_sha256=hashlib.sha256(a.native.read_bytes()).hexdigest() if a.native else None,timing='input creation/reference/journal excluded; packing/upload/submit/wait/download included'),indent=2))
 t=XDMATransport(device=a.device,bdf=a.bdf,mmio_module=root/'generators/fsa/python/fsa/xdma_mmio.py',workspace_base=0,workspace_limit=24576,enable_metrics=True,native_shadow_library=a.native)
 b=AttentionBackend(t,workspace_base=0,workspace_limit=24576);observer=PollObserver(b.port);b.port=observer
 m=DeviceMetrics(t,base=0x9000,clock_hz=150000000,provenance=provenance)
 gen=torch.Generator().manual_seed(20261203)
 try:
  with (a.out/'requests.jsonl').open('x') as f:
   for nq,nk,d in [(16,16,16),(16,16,64),(16,16,128),(128,128,64),(1,1024,16),(1,1024,64),(1,1024,128),(1024,1024,64)]:
    c=dict(name=f'q{nq}-k{nk}-d{d}',query_start=nk-nq,causal=True)
    for key,n,dtype in [('q',nq,torch.float16),('k',nk,torch.float16),('v',nk,torch.float32)]:c[key]=(torch.randint(-8,9,(n,d),generator=gen).float()/8).to(dtype)
    ref=reference(c)
    for i,phase in enumerate(['session_cold']+['warmup']*3+['measured']*10):
     prov=dict(provenance,shape=[nq,nk,d],case=c['name'])
     try:
      y,row=measure_request(lambda:b.attention(c['q'],c['k'],c['v'],query_start=c['query_start'],causal=True),provenance=prov,phase=phase,request_id=f'{c["name"]}-{i}',observer=observer,metrics=m)
     except BaseException as exc:
      if hasattr(exc,'p1_record'):f.write(json.dumps(exc.p1_record)+'\n');f.flush()
      raise
     err=float(((y.double()-ref).abs()/(1+ref.abs())).max());row['max_mixed_error']=err;row['numerical_pass']=bool(torch.isfinite(y).all()) and err<=0.002
     f.write(json.dumps(row)+'\n');f.flush()
     if not row['numerical_pass'] or not row['device_metrics']['status']['valid_complete_window']:raise RuntimeError('numerical/window failed')
     raw=row['device_metrics']['raw']
     if raw['descriptor_fires']!=row['backend_trace']['submitted_tiles'] or raw['done_fires']!=raw['descriptor_fires']:raise RuntimeError('descriptor accounting mismatch')
     print(c['name'],phase,i,round(row['request_seconds']*1000,3),'ms',flush=True)
 finally:t.close()
if __name__=='__main__':main()
