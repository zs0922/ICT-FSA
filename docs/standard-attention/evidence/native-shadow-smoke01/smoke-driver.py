import os,json,subprocess,hashlib,sys
from pathlib import Path
R=Path('/home/zhangsi/ICT-FSA/standard-attention-native-75b493ed')
PY='/home/zhangsi/ICT-FSA/ict-fsa-a150-llm-attempt01/source/generators/fsa/python/.venv/bin/python'
BIT=Path('/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238/bits-experimental01/STANDARD-ATTENTION-A150-APB100_EXPERIMENTAL.bit')
SHA='91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43'
report=R/'native-smoke01.json';state=dict(status='preflight',pid=os.getpid(),results=[])
def save():report.write_text(json.dumps(state,indent=2)+'\n')
assert not report.exists();save()
try:
 assert Path('/proc/sys/kernel/random/boot_id').read_text().strip()=='e5e90c76-6367-49fd-a832-e0ef0224e6d1'
 assert hashlib.sha256(BIT.read_bytes()).hexdigest()==SHA
 assert '0000:18:00.0' in Path('/sys/class/xdma/xdma0_user/device').resolve().parts
 assert subprocess.run(['fuser','/dev/xdma0_user','/dev/xdma0_h2c_0','/dev/xdma0_c2h_0'],capture_output=True).returncode==1
 build=json.loads((R/'native-build01/build.json').read_text());lib=Path(build['binary'])
 assert hashlib.sha256(lib.read_bytes()).hexdigest()==build['binary_sha256']
 env=dict(os.environ,PYTHONPATH='/home/zhangsi/ICT-FSA/standard-attention-runtime-cb5c4d3f/model-packages-attempt02')
 for mode in ('python','native'):
  out=R/('smoke-'+mode+'-attempt01');assert not out.exists()
  cmd=[PY,'-u',str(R/'examples/standard_attention/run_pretrained_fpga.py'),'--model','llama-instruct','--snapshot','/home/zhangsi/ICT-FSA/model-snapshots/Llama-3.2-1B/models--meta-llama--Llama-3.2-1B-Instruct/snapshots/9213176726f574b556790deb65791e0c5aa438b6','--out',str(out),'--bitstream',str(BIT),'--confirm-loaded-bit-sha256',SHA,'--exclusive-device-and-workspace','--device','xdma0','--bdf','0000:18:00.0','--mmio-module',str(R/'generators/fsa/python/fsa/xdma_mmio.py'),'--workspace-base','0','--new-tokens','4','--threads','4','--causal-prefix']
  if mode=='native':cmd+=['--native-shadow-library',str(lib)]
  state.update(status='running_'+mode,command=cmd);save()
  with (R/('smoke-'+mode+'-attempt01.log')).open('x') as log:subprocess.run(cmd,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
  s=json.loads((out/'summary.json').read_text());assert s['status']=='completed_measurement';assert s['native_ids']==s['teacher_forced_ids']==s['free_ids']
  state['results'].append(dict(mode=mode,path=str(out),tokens=s['free_ids']));save()
 state['status']='completed_pending_independent_audit';save()
except BaseException as e:
 state.update(status='failed',error=repr(e),recovery='retain all outputs; no retry/reset');save();raise
