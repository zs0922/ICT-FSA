#!/usr/bin/env python3
"""Compare Python/native FIFO submission on saved inputs; same cached compiler."""
import argparse
import json
import statistics
import time
import subprocess
from pathlib import Path
from run import FsaBackend, TinyEncoder, np, torch, metrics, sha, ROOT


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runs',type=Path,nargs='+',required=True)
    p.add_argument('--modes',nargs='+',choices=['python','native'],default=['python','native'])
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--export',type=Path,required=True)
    p.add_argument('--native-library',type=Path,required=True)
    p.add_argument('--device',required=True);p.add_argument('--bdf',required=True)
    p.add_argument('--loaded-confirmation',required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    report=dict(status='started',source_commit=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip(),
                library=str(a.native_library),library_sha256=sha(a.native_library),
                rows=[],fpga_calls=0,fallback_calls=0, modes=a.modes,
                source_status=subprocess.check_output(['git','-C',str(ROOT),'status','--porcelain','--untracked-files=no'],text=True),
                export_manifest=json.loads((a.export/'experiment.json').read_text()),
                device=a.device,bdf=a.bdf,loaded_confirmation=a.loaded_confirmation)
    def save():(a.out/'manifest.json').write_text(json.dumps(report,indent=2)+'\n')
    save()
    try:
        for run in a.runs:
            m=json.loads((run/'manifest.json').read_text());assert m['status']=='passed'
            for entry in m['results']:
                if entry['mode']!='cached_fast':continue
                n=entry['seq'];folder=run/f'seq{n}'
                if m['task']=='attention':
                    inputs=[[np.load(folder/f'{name}-{i}.npy') for name in ('q','k','v')] for i in range(6)]
                    def call(b,i):return b.attention(*inputs[i])
                else:
                    model=TinyEncoder();model.load_state_dict(torch.load(folder/'weights.pt',map_location='cpu',weights_only=True))
                    tokens=[torch.from_numpy(np.load(folder/f'tokens-{i}.npy')) for i in range(6)]
                    def call(b,i):return model(tokens[i],b).numpy()
                for mode in a.modes:
                    row=dict(task=m['task'],seq=n,mode=mode,source_results=str(run),samples=[])
                    report['rows'].append(row)
                    with FsaBackend(export=a.export,device=a.device,bdf=a.bdf,loaded_confirmation=a.loaded_confirmation,
                                    encoder='fast',native_library=a.native_library if mode=='native' else None) as b:
                        try:
                            for i in range(6):
                                start=time.perf_counter();output=call(b,i);elapsed=time.perf_counter()-start
                                check=metrics(output,np.load(folder/f'cached_fast-{i}.npy'))
                                np.save(a.out/f"{m['task']}-{n}-{mode}-{i}.npy",output)
                                row['samples'].append(dict(wall_s=elapsed,vs_prior=check))
                                assert check['finite'] and check['bitwise_equal'], 'Numerical mismatch'
                            row['median_ms']=statistics.median(x['wall_s'] for x in row['samples'][1:])*1000
                            print(m['task'],n,mode,row['median_ms'],flush=True)
                        finally:
                            row['calls']=b.records;report['fpga_calls']+=b.fpga_calls;report['fallback_calls']+=b.fallback_calls;save()
        report['status']='passed'
    except BaseException as exc:
        report.update(status='failed',error=repr(exc));raise
    finally:save()

if __name__=='__main__':main()
