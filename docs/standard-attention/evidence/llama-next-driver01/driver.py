"""Frozen serial Llama validation; stop on error/divergence, never reset/program."""
import json,subprocess,sys
from pathlib import Path
r=Path(__file__).resolve().parent
sys.path.insert(0,str(r/'examples/standard_attention'))
from transformers import AutoTokenizer
from plan_context_extension import exact_prompt
from compare_prefix_model import compare
from compare_prefix_benchmark import compare as compare_benchmark
snapshot=Path('/home/zhangsi/ICT-FSA/model-snapshots/Llama-3.2-1B/models--meta-llama--Llama-3.2-1B-Instruct/snapshots/9213176726f574b556790deb65791e0c5aa438b6')
common=['--model','llama-instruct','--snapshot',str(snapshot),'--new-tokens','4','--threads','4']
chat='What is the capital of France? Answer briefly.'
def execute(script,out,options):
 print('START',out,flush=True)
 dest=r/out
 with (r/(out+'.log')).open('x') as log:
  subprocess.run([sys.executable,'-u',str(r/'examples/standard_attention'/script),*common,'--out',str(dest),*options],stdout=log,stderr=subprocess.STDOUT,check=True)
 s=json.loads((dest/'summary.json').read_text())
 keys=('native_token_ids','emulated_teacher_forced_argmax','emulated_free_token_ids') if script=='run_pretrained_emulation.py' else ('native_ids','teacher_forced_ids','free_ids')
 if not s[keys[0]]==s[keys[1]]==s[keys[2]]:raise RuntimeError('token disagreement; stop and preserve evidence')
 print('COMPLETE',out,flush=True)
 return dest
execute('run_pretrained_emulation.py','software-fixed-chat-out4-attempt01',['--prompt',chat,'--chat-template'])
board=['--bitstream','/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238/bits-experimental01/STANDARD-ATTENTION-A150-APB100_EXPERIMENTAL.bit','--confirm-loaded-bit-sha256','91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43','--exclusive-device-and-workspace','--device','xdma0','--bdf','0000:18:00.0','--workspace-base','0','--mmio-module',str(r/'generators/fsa/python/fsa/xdma_mmio.py')]
paths=[]
for mode in ('full','prefix'):
 paths.append(execute('run_pretrained_fpga.py',f'board-fixed-chat-out4-{mode}-attempt01',board+['--prompt',chat,'--chat-template']+(['--causal-prefix'] if mode=='prefix' else [])))
(r/'chat-pair-comparison.json').write_text(json.dumps(compare(*paths),indent=2)+'\n')
tok=AutoTokenizer.from_pretrained(snapshot,local_files_only=True)
for length in (32,128):
 prompt=exact_prompt(tok,length);paths=[]
 for mode in ('full','prefix'):
  paths.append(execute('run_pretrained_fpga.py',f'benchmark-in{length}-out4-{mode}-attempt01',board+['--prompt',prompt,'--benchmark-pairs','10','--benchmark-warmups','3']+(['--causal-prefix'] if mode=='prefix' else [])))
 (r/f'benchmark-in{length}-pair-comparison.json').write_text(json.dumps(compare_benchmark(*paths),indent=2)+'\n')
(r/'llama-next-completed.json').write_text(json.dumps({'status':'chat_and_two_repeated_pairs_checked_pending_independent_audit'})+'\n')
