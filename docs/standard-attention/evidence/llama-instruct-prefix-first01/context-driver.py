import os,sys,json,subprocess
from pathlib import Path
r=Path('/home/zhangsi/ICT-FSA/standard-attention-runtime-cd1b5753')
snapshot=Path('/home/zhangsi/ICT-FSA/model-snapshots/Llama-3.2-1B/models--meta-llama--Llama-3.2-1B-Instruct/snapshots/9213176726f574b556790deb65791e0c5aa438b6')
sys.path.insert(0,str(r/'examples/standard_attention'))
from plan_context_extension import exact_prompt
from transformers import AutoTokenizer
tok=AutoTokenizer.from_pretrained(snapshot,local_files_only=True)
for length in (32,128):
 prompt=exact_prompt(tok,length)
 for mode in ('full','prefix'):
  out=r/f'board-in{length}-out4-{mode}-attempt01'
  args=[sys.executable,'-u',str(r/'examples/standard_attention/run_pretrained_fpga.py'),'--model','llama-instruct','--snapshot',str(snapshot),'--out',str(out),'--prompt',prompt,'--new-tokens','4','--threads','4','--bitstream','/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238/bits-experimental01/STANDARD-ATTENTION-A150-APB100_EXPERIMENTAL.bit','--confirm-loaded-bit-sha256','91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43','--exclusive-device-and-workspace','--device','xdma0','--bdf','0000:18:00.0','--workspace-base','0','--mmio-module',str(r/'generators/fsa/python/fsa/xdma_mmio.py')]
  if mode=='prefix':args+=['--causal-prefix']
  print('START',length,mode,flush=True)
  with Path(str(out)+'.log').open('x') as log:subprocess.run(args,stdout=log,stderr=subprocess.STDOUT,check=True)
  s=json.loads((out/'summary.json').read_text())
  if not s['native_ids']==s['teacher_forced_ids']==s['free_ids']:raise RuntimeError('token divergence; stop')
  print('COMPLETE',length,mode,flush=True)
(r/'context32-128-completed.json').write_text(json.dumps({'runs':4,'status':'completed_token_agreement_pending_independent_audit'})+'\n')
