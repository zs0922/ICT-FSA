"""Frozen deferred EOS board check. No programming/reset/retry; cancel between calls."""
import hashlib,json,os,subprocess,sys,time
from pathlib import Path
import torch

R=Path('/home/zhangsi/ICT-FSA/standard-attention-runtime-e8ff17ed')
G=Path('/home/zhangsi/ICT-FSA/standard-attention-generate-a5374b15')
PYTHON='/home/zhangsi/ICT-FSA/ict-fsa-a150-llm-attempt01/source/generators/fsa/python/.venv/bin/python'
MATRIX_PID=1318677
START_TICKS='9291150'
BOOT='e5e90c76-6367-49fd-a832-e0ef0224e6d1'
BIT=Path('/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238/bits-experimental01/STANDARD-ATTENTION-A150-APB100_EXPERIMENTAL.bit')
BIT_SHA='91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43'
REFERENCE=G/'software-chat-reference-attempt01'
REFERENCE_HASHES={'provenance.json': '2d4a3d2cb116dd94b7708172a1a36805929c236a56fa595cc91899b42f4aa2e6', 'summary.json': '84f5191dab849e9106eb2d9d044bb1c3bba55662f7c82633563dcb98f5d10404', 'logits.pt': 'e5bac1ea226e85971549ad004835dc5ab16258a700406e62a7829f640a3290e7'}
PLAN_SHA='34b286835c704088968367909477d6c58cce59b7f225ed4e728077f144470df6'
MMIO_SHA='a729841731a3d7e9c66636aaee816e096b0b990a2ea027dfeea0850d6cf8934b'
sys.path.insert(0,str(G/'examples/standard_attention'))
from compare_prefix_model import compare,prefix_budget
from plan_context_extension import budget
from run_llama_extension import verify_sources
from generation_reference import validate_reference,native_consistency

torch.set_num_threads(4)
report=G/'after-matrix-generate01.json'
cancel=G/'after-matrix-generate01.cancel'
state=dict(status='waiting_for_matrix',worker_pid=os.getpid(),matrix_pid=MATRIX_PID,
           device_access_possible=False,driver_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),pairs=[],eos_modes=[])
with report.open('x') as f:json.dump(state,f,indent=2);f.write('\n')
def save():report.write_text(json.dumps(state,indent=2)+'\n')
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class StopRequested(Exception):pass
def preflight():
    if Path('/proc/sys/kernel/random/boot_id').read_text().strip()!=BOOT:raise RuntimeError('boot changed; loaded image requires operator confirmation')
    if cancel.exists():raise StopRequested('cancelled before next board call')
def check_eos(out,mode):
    s=json.loads((out/'summary.json').read_text());p=json.loads((out/'provenance.json').read_text())
    c=json.loads((out/'calls.json').read_text());t=torch.load(out/'logits.pt',weights_only=True,map_location='cpu')
    if s['status']!='completed_numerical_measurement' or not s['token_ids_match'] or not s['native_repeat_consistent']:raise RuntimeError('incomplete EOS result')
    if p['mode']!='fpga' or p['causal_prefix']!=(mode=='prefix'):raise RuntimeError('wrong EOS mode')
    for n,h in p['source_hashes'].items():
        if digest(G/'examples/standard_attention'/n)!=h:raise RuntimeError('EOS source mismatch')
    if not native_consistency(s['native'],s['native_repeat'],t['native'],t['native_repeat'])['passed']:raise RuntimeError('saved current native repeats differ')
    checked=validate_reference(REFERENCE,p,s['native'],t['native'],s['prompt_token_ids'])
    if checked['files']!=REFERENCE_HASHES or s['reference_check']['files']!=REFERENCE_HASHES:raise RuntimeError('reference file mismatch')
    for kind in ('native','native_repeat','backend'):
        if s[kind]['stop_reason']!='eos' or len(s[kind]['token_ids'])!=8 or s[kind]['token_ids'][-1]!=128009 or len(t[kind])!=8:raise RuntimeError('wrong EOS stop')
        for x,token in zip(t[kind],s[kind]['token_ids']):
            if not torch.isfinite(x).all() or int(x.argmax())!=token:raise RuntimeError('saved EOS logits/token mismatch')
    want=(prefix_budget if mode=='prefix' else budget)(45,8,32,layers=16,head_dim=64)
    if len(c)!=128 or s['accounting']['attention_dispatches']!=128:raise RuntimeError('missing EOS dispatches')
    for k,v in [('submitted_tiles',want['tiles']),('completed_tiles',want['tiles']),('uploaded_bytes',want['upload_bytes']),('downloaded_bytes',want['download_bytes'])]:
        if s['accounting'][k]!=v or sum(x['backend'][k] for x in c)!=v:raise RuntimeError('EOS traffic mismatch: '+k)
    if any(x['backend']['execution']!='xdma-sa01-unverified-image' for x in c):raise RuntimeError('non-XDMA EOS evidence')
    return t,dict(mode=mode,out=str(out),generated_tokens=8,attention_dispatches=128,budget=want,
                  max_logit_abs=max(float((x-y).abs().max()) for x,y in zip(t['native'],t['backend'])))
try:
    deadline=time.monotonic()+8*3600
    while True:
        preflight()
        try:raw=Path(f'/proc/{MATRIX_PID}/stat').read_text();parts=raw[raw.rfind(')')+1:].split()
        except FileNotFoundError:break
        if parts[0]=='Z':break
        try:cmd=Path(f'/proc/{MATRIX_PID}/cmdline').read_bytes().split(b'\0')
        except FileNotFoundError:break
        if parts[19]!=START_TICKS or b'--execute' not in cmd or not any(b'run_llama_extension.py' in s for s in cmd):raise RuntimeError('matrix PID identity changed')
        if time.monotonic()>deadline:raise TimeoutError('matrix observation deadline; no board action taken')
        state['last_live_observation_epoch']=time.time();save();time.sleep(30)
    preflight();state['status']='verifying_completed_matrix';save()
    terminal=json.loads((R/'llama-extension-execution-attempt02.json').read_text())
    if terminal['status']!='five_pairs_checked_pending_independent_audit' or len(terminal['pairs'])!=5:raise RuntimeError('matrix did not complete successfully')
    planpath=R/'llama-extension-plan-attempt01.json'
    if digest(planpath)!=PLAN_SHA:raise RuntimeError('matrix plan changed')
    plan=json.loads(planpath.read_text());verify_sources(plan)
    for i in range(0,10,2):
        full,prefix=plan['entries'][i:i+2]
        for e in (full,prefix):
            p=json.loads((Path(e['out'])/'provenance.json').read_text())
            for n,h in p['source_hashes'].items():
                if digest(R/'examples/standard_attention'/n)!=h:raise RuntimeError('matrix result/source mismatch')
        state['pairs'].append(compare(full['out'],prefix['out']))
    for name,h in REFERENCE_HASHES.items():
        if digest(REFERENCE/name)!=h:raise RuntimeError('reference changed')
    provenance=json.loads((REFERENCE/'provenance.json').read_text())
    for n,h in provenance['source_hashes'].items():
        if digest(G/'examples/standard_attention'/n)!=h:raise RuntimeError('generate source changed')
    if digest(G/'generators/fsa/python/fsa/xdma_mmio.py')!=MMIO_SHA or digest(BIT)!=BIT_SHA:raise RuntimeError('MMIO/image file changed')
    if '0000:18:00.0' not in str(Path('/sys/class/xdma/xdma0_user/device').resolve()).split('/'):raise RuntimeError('device mapping changed')
    owner=subprocess.run(['fuser','/dev/xdma0_user','/dev/xdma0_h2c_0','/dev/xdma0_c2h_0'],capture_output=True)
    if owner.returncode!=1:raise RuntimeError('device occupied or fuser check failed')
    state['status']='matrix_checked_eos_pending';save();tensors=[]
    for mode in ('full','prefix'):
        preflight();out=G/f'fpga-chat-generate-{mode}-attempt01'
        if out.exists():raise RuntimeError('preserve existing EOS output')
        command=[PYTHON,'-u',str(G/'examples/standard_attention/run_pretrained_generate.py'),
            '--mode','fpga','--model','llama-instruct','--snapshot','/home/zhangsi/ICT-FSA/model-snapshots/Llama-3.2-1B/models--meta-llama--Llama-3.2-1B-Instruct/snapshots/9213176726f574b556790deb65791e0c5aa438b6',
            '--out',str(out),'--chat-template','--max-new-tokens','16','--threads','4','--reference-result',str(REFERENCE),
            '--bitstream',str(BIT),'--confirm-loaded-bit-sha256',BIT_SHA,'--exclusive-device-and-workspace',
            '--device','xdma0','--bdf','0000:18:00.0','--mmio-module',str(G/'generators/fsa/python/fsa/xdma_mmio.py')]
        if mode=='prefix':command.append('--causal-prefix')
        state.update(status='running_eos_'+mode,device_access_possible=True);save()
        print('START EOS',mode,flush=True)
        with Path(str(out)+'.log').open('x') as log:subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,check=True)
        values,review=check_eos(out,mode);tensors.append(values);state['eos_modes'].append(review);save()
    for kind in ('native','native_repeat','backend'):
        if any(not torch.equal(x,y) for x,y in zip(tensors[0][kind],tensors[1][kind])):raise RuntimeError('cross-schedule EOS logits differ')
    state['status']='two_eos_fpga_modes_checked_pending_independent_audit';save()
    print('COMPLETE EOS modes',flush=True)
except BaseException as exc:
    state.update(status='cancelled' if isinstance(exc,StopRequested) else 'failed',error=repr(exc),recovery='preserve outputs; no retry/reset; closing process is not DMA cancellation');save();raise
