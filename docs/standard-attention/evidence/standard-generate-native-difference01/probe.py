import sys,json,time,os
from pathlib import Path
import torch,transformers
r=Path('/home/zhangsi/ICT-FSA/standard-attention-generate-55db7490')
sys.path.insert(0,str(r/'examples/standard_attention'))
from transformers import AutoTokenizer,AutoModelForCausalLM
from run_pretrained_emulation import prompt_tokens
from standard_generate import generate
out=Path('/home/zhangsi/ICT-FSA/standard-attention-generate-55db7490/native-repeat-probe01');out.mkdir(exist_ok=False)
snapshot=Path('/home/zhangsi/ICT-FSA/model-snapshots/Llama-3.2-1B/models--meta-llama--Llama-3.2-1B-Instruct/snapshots/9213176726f574b556790deb65791e0c5aa438b6')
torch.set_num_threads(4);torch.manual_seed(42)
tok=AutoTokenizer.from_pretrained(snapshot,local_files_only=True)
m=AutoModelForCausalLM.from_pretrained(snapshot,local_files_only=True,torch_dtype=torch.float32,attn_implementation='eager').eval()
tokens=prompt_tokens(tok,'What is the capital of France? Answer briefly.',chat_template=True)
records=[];saved={}
for name,threads in [('four-a',4),('four-b',4),('one',1),('four-c',4)]:
 torch.set_num_threads(threads);start=time.perf_counter();result=generate(m,tokens,max_new_tokens=16);saved[name]=result.pop('logits')
 records.append(dict(name=name,threads=torch.get_num_threads(),seconds=time.perf_counter()-start,**result))
 torch.save(saved,out/'logits.pt');(out/'summary.json').write_text(json.dumps(dict(torch=torch.__version__,transformers=transformers.__version__,attention=m.config._attn_implementation,matmul_precision=torch.get_float32_matmul_precision(),mkldnn_enabled=torch.backends.mkldnn.enabled,deterministic_algorithms=torch.are_deterministic_algorithms_enabled(),cpu_capability=torch.backends.cpu.get_cpu_capability(),records=records),indent=2)+'\n')
 print('COMPLETE',name,flush=True)
