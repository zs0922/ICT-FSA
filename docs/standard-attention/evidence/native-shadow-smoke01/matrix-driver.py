"""Frozen serial Python/native comparison; no reset, retry or programming."""
import os,sys,json,hashlib,subprocess,time
from pathlib import Path
R=Path('/home/zhangsi/ICT-FSA/standard-attention-native-75b493ed')
PY='/home/zhangsi/ICT-FSA/ict-fsa-a150-llm-attempt01/source/generators/fsa/python/.venv/bin/python'
SNAP='/home/zhangsi/ICT-FSA/model-snapshots/Llama-3.2-1B/models--meta-llama--Llama-3.2-1B-Instruct/snapshots/9213176726f574b556790deb65791e0c5aa438b6'
BIT=Path('/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238/bits-experimental01/STANDARD-ATTENTION-A150-APB100_EXPERIMENTAL.bit')
SHA='91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43'
os.environ['PYTHONPATH']='/home/zhangsi/ICT-FSA/standard-attention-runtime-cb5c4d3f/model-packages-attempt02'
sys.path.insert(0,os.environ['PYTHONPATH']);sys.path.insert(0,str(R/'examples/standard_attention'))
import torch
from transformers import AutoTokenizer
from plan_context_extension import exact_prompt
from compare_prefix_benchmark import check_samples
from compare_prefix_model import prefix_budget
from run_context_extension import review_case
torch.set_num_threads(4)
report=R/'native-matrix01.json';assert not report.exists()
state=dict(status='preflight',pid=os.getpid(),pairs=[],device_access_possible=False)
def save():report.write_text(json.dumps(state,indent=2)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def preflight():
 assert Path('/proc/sys/kernel/random/boot_id').read_text().strip()=='e5e90c76-6367-49fd-a832-e0ef0224e6d1'
 if (R/'native-matrix01.cancel').exists():raise RuntimeError('cancel flag; no next board call')
 assert '0000:18:00.0' in Path('/sys/class/xdma/xdma0_user/device').resolve().parts
 assert subprocess.run(['fuser','/dev/xdma0_user','/dev/xdma0_h2c_0','/dev/xdma0_c2h_0'],capture_output=True).returncode==1
save()
try:
 assert json.loads((R/'native-smoke01.json').read_text())['status']=='completed_pending_independent_audit'
 assert sha(BIT)==SHA
 build=json.loads((R/'native-build01/build.json').read_text());lib=Path(build['binary']);assert sha(lib)==build['binary_sha256']
 tokenizer=AutoTokenizer.from_pretrained(SNAP,local_files_only=True)
 frozen={str(p.relative_to(R)):sha(p) for p in (R/'examples/standard_attention').glob('*.py')}
 frozen['examples/standard_attention/native_shadow.c']=sha(R/'examples/standard_attention/native_shadow.c')
 frozen['generators/fsa/python/fsa/xdma_mmio.py']=sha(R/'generators/fsa/python/fsa/xdma_mmio.py')
 state['source_hashes']=frozen;state['native_build']=build;save()
 for length,outputs in ((32,4),(128,4),(128,32),(128,128)):
  prompt=exact_prompt(tokenizer,length);roots=[]
  # Alternate mode order across workloads; CPU alternates within every run.
  modes=('python','native') if (length,outputs) in ((32,4),(128,32)) else ('native','python')
  for mode in modes:
   preflight()
   for n,h in frozen.items():assert sha(R/n)==h
   assert sha(lib)==build['binary_sha256']
   out=R/f'bench-in{length}-out{outputs}-{mode}-attempt01';assert not out.exists()
   cmd=[PY,'-u',str(R/'examples/standard_attention/run_pretrained_fpga.py'),'--model','llama-instruct','--snapshot',SNAP,'--out',str(out),'--bitstream',str(BIT),'--confirm-loaded-bit-sha256',SHA,'--exclusive-device-and-workspace','--device','xdma0','--bdf','0000:18:00.0','--mmio-module',str(R/'generators/fsa/python/fsa/xdma_mmio.py'),'--workspace-base','0','--prompt',prompt,'--new-tokens',str(outputs),'--threads','4','--causal-prefix','--benchmark-pairs','10','--benchmark-warmups','3']
   if mode=='native':cmd+=['--native-shadow-library',str(lib)]
   state.update(status='running',case=dict(input_tokens=length,output_tokens=outputs,mode=mode,out=str(out)),command=cmd,device_access_possible=True);save()
   print('START',length,outputs,mode,flush=True)
   with Path(str(out)+'.log').open('x') as log:
    child=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=os.environ)
    state['child_pid']=child.pid;save();rc=child.wait()
   if rc:raise RuntimeError(f'child exit {rc}; retain output, no retry')
   p=json.loads((out/'provenance.json').read_text());s=json.loads((out/'summary.json').read_text())
   for n,h in p['source_hashes'].items():assert sha(R/'examples/standard_attention'/n)==h
   assert bool(p['native_shadow_library'])==(mode=='native')
   if mode=='native':assert p['native_shadow_sha256']==build['binary_sha256']
   check_samples(out,length=length,outputs=outputs,heads=32,prefix=True,layers=16,head_dim=64)
   review_case(dict(out=str(out),model='llama-instruct',prompt=prompt,input_tokens=length,output_tokens=outputs,prompt_token_ids=s['prompt_token_ids'][0],per_trajectory_budget=prefix_budget(length,outputs,32,layers=16,head_dim=64)))
   roots.append(out)
  a,b=[torch.load(p/'logits.pt',weights_only=True,map_location='cpu') for p in roots]
  for k in ('native','teacher_forced','free'):
   assert len(a[k])==len(b[k])==outputs
   assert all(torch.equal(x,y) for x,y in zip(a[k],b[k])), 'cross-mode logits differ; retain for review'
  state['pairs'].append(dict(input_tokens=length,output_tokens=outputs,roots=list(map(str,roots)),status='checked_pending_independent_audit'));save()
  print('CHECKED',length,outputs,flush=True)
 state.update(status='four_pairs_complete_pending_independent_audit');save()
except BaseException as e:
 state.update(status='failed',error=repr(e),recovery='preserve outputs; no retry/reset; process exit is not cancellation');save();raise
