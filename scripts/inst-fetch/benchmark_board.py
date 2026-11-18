#!/usr/bin/env python3
"""Explicitly confirmed NEW fetch image only. No programming, reset or fallback."""
import argparse
import json
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'generators/fsa/python'),str(ROOT/'generators/easyfloat')]
import numpy as np
from fsa.fetch_backend import FetchBackend
from fsa.attention_backend import ReferenceBackend, sha

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--export',type=Path,required=True)
p.add_argument('--device',required=True);p.add_argument('--bdf',required=True)
p.add_argument('--loaded-bit-sha256',required=True,help='Operator attestation of actual programmed image; not automatic hardware detection')
p.add_argument('--out',type=Path,required=True)
p.add_argument('--seq',type=int,nargs='+',default=[16,64,128,256,512,1024])
p.add_argument('--submission',choices=['fetch','mmio'],default='fetch')
p.add_argument('--native-library',type=Path,help='Optional existing native MMIO library, only with --submission mmio')
p.add_argument('--repeat',type=int,default=3)
p.add_argument('--timeout',type=float,default=60)
a=p.parse_args()
if a.repeat<1 or any(n<16 or n>1024 or n%16 for n in a.seq):p.error('Invalid repetitions/sequence')
m=json.loads((a.export/'experiment.json').read_text())
if a.loaded_bit_sha256!=m['bitstream']['sha256']:p.error('Loaded image attestation must match export SHA256')
a.out.mkdir(parents=True,exist_ok=False)
(a.out/'identity.json').write_text(json.dumps(dict(export=m,operator_loaded_sha256=a.loaded_bit_sha256,
    identity_source='operator attestation + export integrity + IF01 capability; no on-chip build ID',device=a.device,bdf=a.bdf),indent=2)+'\n')
ref=ReferenceBackend('easyfloat');records=[]
with FetchBackend(export=a.export,device=a.device,bdf=a.bdf,loaded_confirmation=a.loaded_bit_sha256,
                  timeout_s=a.timeout,encoder='fast',submission=a.submission,native_library=a.native_library) as backend:
    for seq in a.seq:
        for trial in range(a.repeat):
            rng=np.random.default_rng(trial)
            arrays=[rng.random((seq,16)).astype(np.float16) for _ in range(3)]
            case=a.out/f'seq{seq}-trial{trial}';case.mkdir()
            try:
                actual=backend.attention(*arrays)
                t=time.perf_counter();expected=ref.attention(*arrays);ref_s=time.perf_counter()-t
                equal=bool(np.array_equal(actual.view(np.uint32),expected.view(np.uint32)))
                record=dict(seq=seq,trial=trial,seed=trial,bitwise_equal=equal,
                    reference_s=ref_s,fpga=backend.records[-1],fallback_calls=backend.fallback_calls)
                (case/'result.json').write_text(json.dumps(record,indent=2)+'\n')
                records.append(record)
                print(json.dumps(record),flush=True)
                if not equal:
                    np.save(case/'actual.npy',actual);np.save(case/'expected.npy',expected)
                    raise RuntimeError('Numerical failure: stopped; no fallback')
            except BaseException as exc:
                (case/'failure.json').write_text(json.dumps(dict(error=repr(exc),records=backend.records[-1:]),indent=2)+'\n')
                raise
(a.out/'summary.json').write_text(json.dumps(records,indent=2)+'\n')
print('COMPLETE: all requested calls bitwise equal to PyEasyFloat; timings include instruction upload.')
