"""Serial frozen-plan acceptance, no retry/reset/programming or hidden fallback."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from compare_prefix_benchmark import compare as compare_benchmark
from compare_prefix_model import compare, prefix_budget
from plan_context_extension import budget
from run_context_extension import review_case


def verify_sources(plan):
    root=Path(plan['runtime']).resolve()
    if not plan['runtime_source_hashes']:raise ValueError('missing frozen source hashes')
    for relative,want in plan['runtime_source_hashes'].items():
        path=(root/relative).resolve()
        if not path.is_relative_to(root) or hashlib.sha256(path.read_bytes()).hexdigest()!=want:
            raise ValueError('frozen source mismatch: '+relative)


def execute(command,out):
    out=Path(out)
    if out.exists():raise ValueError('existing output; preserve it: '+str(out))
    out.parent.mkdir(parents=True,exist_ok=True)
    with Path(str(out)+'.log').open('x') as log:
        subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,check=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--benchmark-root',type=Path,required=True)
    p.add_argument('--review-out',type=Path,required=True)
    p.add_argument('--execute',action='store_true',help='without this flag only check sources/prerequisites; no board access')
    a=p.parse_args();plan=json.loads(a.plan.read_text())
    if plan['status']!='planned_not_executed' or plan['device_access'] is not False:
        raise ValueError('expected unexecuted plan')
    if plan['model_revision']!='9213176726f574b556790deb65791e0c5aa438b6':raise ValueError('wrong model')
    names=('decode32-out16','chat45-out16','context256-out4','context512-out4','context1024-out4')
    entries=plan['entries']
    if [(e['name'],e['mode']) for e in entries]!=[(n,m) for n in names for m in ('full','prefix')]:
        raise ValueError('incomplete or reordered finite matrix')
    verify_sources(plan)
    root=Path(plan['runtime']).resolve()
    sizes={'decode32-out16':(32,16),'chat45-out16':(45,16),
           'context256-out4':(256,4),'context512-out4':(512,4),'context1024-out4':(1024,4)}
    for e in entries:
        command=e['command']
        if (e['input_tokens'],e['output_tokens'])!=sizes[e['name']] or len(e['prompt_token_ids'])!=e['input_tokens']:
            raise ValueError('planned workload dimensions changed')
        want=(prefix_budget if e['mode']=='prefix' else budget)(e['input_tokens'],e['output_tokens'],32,layers=16,head_dim=64)
        if e['per_trajectory_budget']!=want:raise ValueError('planned traffic budget changed')
        if Path(command[2]).resolve()!=root/'examples/standard_attention/run_pretrained_fpga.py':
            raise ValueError('unexpected board runner')
        for flag,want in [('--model','llama-instruct'),('--out',e['out']),('--prompt',e['prompt']),
                          ('--new-tokens',str(e['output_tokens']))]:
            if command.count(flag)!=1 or command[command.index(flag)+1]!=want:raise ValueError('command/entry mismatch: '+flag)
        if ('--causal-prefix' in command)!=(e['mode']=='prefix'):raise ValueError('schedule mismatch')
        if ('--chat-template' in command)!=(e['name']=='chat45-out16'):raise ValueError('chat mode mismatch')
        if '--exclusive-device-and-workspace' not in command:raise ValueError('missing explicit device/workspace ownership')
        if not Path(e['out']).resolve().is_relative_to(root):raise ValueError('output outside planned runtime')
        if Path(e['out']).exists() or Path(e['out']+'.log').exists():raise ValueError('existing planned output/log')
    # Recompute prerequisites from raw protocol samples and saved logits, not a PASS marker.
    prerequisites={str(n):compare_benchmark(
        a.benchmark_root/f'benchmark-in{n}-out4-full-attempt01',
        a.benchmark_root/f'benchmark-in{n}-out4-prefix-attempt01') for n in (32,128)}
    for n in (32,128):
        provenance=json.loads((a.benchmark_root/f'benchmark-in{n}-out4-full-attempt01/provenance.json').read_text())
        for name,want in provenance['source_hashes'].items():
            if Path(name).name!=name or hashlib.sha256((root/'examples/standard_attention'/name).read_bytes()).hexdigest()!=want:
                raise ValueError('prerequisite source differs from frozen runtime')
        if hashlib.sha256((root/'generators/fsa/python/fsa/xdma_mmio.py').read_bytes()).hexdigest()!=provenance['mmio_module_sha256']:
            raise ValueError('prerequisite MMIO module differs from frozen runtime')
    report=dict(status='prerequisites_checked',device_access=False,
                plan_sha256=hashlib.sha256(a.plan.read_bytes()).hexdigest(),prerequisites=prerequisites,pairs=[])
    with a.review_out.open('x') as f:json.dump(report,f,indent=2);f.write('\n')
    if not a.execute:
        print('CHECKED: frozen plan and repeated prerequisites; zero board access');return
    report.update(status='running',active_phase=None,
        device_access_scope='conservative possible access once board subprocess starts; participation requires per-case traces')
    a.review_out.write_text(json.dumps(report,indent=2)+'\n')
    try:
        for i in range(0,len(entries),2):
            pair=entries[i:i+2]
            # New16-output trajectories first pass software protocol emulation.
            if pair[0]['output_tokens']==16:
                e=pair[0];cmd=e['command'];out=e['out']+'-software'
                software=[cmd[0],'-u',str(root/'examples/standard_attention/run_pretrained_emulation.py'),
                    '--model','llama-instruct','--snapshot',cmd[cmd.index('--snapshot')+1],
                    '--out',out,'--prompt',e['prompt'],'--new-tokens','16','--threads','4']
                if '--chat-template' in cmd:software.append('--chat-template')
                report['active_phase']=dict(kind='software',case=e['name'])
                a.review_out.write_text(json.dumps(report,indent=2)+'\n')
                print('START software',e['name'],flush=True);verify_sources(plan);execute(software,out)
                s=json.loads((Path(out)/'summary.json').read_text())
                if not s['native_token_ids']==s['emulated_teacher_forced_argmax']==s['emulated_free_token_ids']:
                    raise ValueError('software token divergence; stop')
                if s['prompt_token_ids']!=[e['prompt_token_ids']]:raise ValueError('software prompt changed')
            for e in pair:
                print('START board',e['name'],e['mode'],flush=True)
                verify_sources(plan);report['device_access']=True
                report['active_phase']=dict(kind='board',case=e['name'],mode=e['mode'])
                a.review_out.write_text(json.dumps(report,indent=2)+'\n')
                execute(e['command'],e['out'])
                review_case(e)
            report['pairs'].append(compare(pair[0]['out'],pair[1]['out']))
            report['active_phase']=None
            print('CHECKED pair',pair[0]['name'],flush=True)
            a.review_out.write_text(json.dumps(report,indent=2)+'\n')
        report['status']='five_pairs_checked_pending_independent_audit'
    except BaseException as exc:
        report.update(status='failed',error=repr(exc),recovery='preserve all outputs; stop; no reset/retry; physical quiescence unverified')
        raise
    finally:
        a.review_out.write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':main()
