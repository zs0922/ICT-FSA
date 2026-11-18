#!/usr/bin/env python3
"""Software/FPGA validation with explicit execution identity and fresh outputs."""
import argparse
import hashlib
import json
import platform
import os
import statistics
import subprocess
import sys
import time
import traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/"generators/fsa/python"),str(ROOT/"generators/easyfloat")]
import numpy as np
import torch
from fsa.attention_backend import FsaBackend, ReferenceBackend, BASE, BIT_SHA, sha
from tiny_model import TinyEncoder

def metrics(a,b):
    a,b=np.asarray(a,dtype=np.float32),np.asarray(b,dtype=np.float32)
    d=a-b
    return dict(bitwise_equal=bool(np.array_equal(a.view(np.uint32),b.view(np.uint32))),
                finite=bool(np.isfinite(a).all() and np.isfinite(b).all()),
                mae=float(np.abs(d).mean()),maxerr=float(np.abs(d).max()),
                rmse=float(np.sqrt(np.mean(d*d))),
                rel_l2=float(np.linalg.norm(d)/(np.linalg.norm(b)+1e-12)))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--backend",choices=["torch","easyfloat","fpga"],default="torch")
    p.add_argument("--task",choices=["attention","model"],default="attention")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--export",type=Path)
    p.add_argument("--device");p.add_argument("--bdf");p.add_argument("--loaded-confirmation")
    p.add_argument("--repeats",type=int,default=5)
    a=p.parse_args()
    if a.repeats<1:p.error("repeats must be positive")
    if a.backend=="fpga" and not all((a.export,a.device,a.bdf,a.loaded_confirmation)):
        p.error("FPGA requires export, device, bdf and loaded-confirmation")
    a.out.mkdir(parents=True,exist_ok=False)
    manifest=dict(status="started",baseline=BASE,backend=a.backend,task=a.task,
                  semantics="noncausal_random_weight_encoder" if a.task=="model" else "noncausal_attention",
                  python=platform.python_version(),interpreter=sys.executable,
                  threads={n:os.environ.get(n) for n in ("OMP_NUM_THREADS","MKL_NUM_THREADS")},
                  argv=sys.argv, numpy=np.__version__,torch=torch.__version__,
                  source_commit=subprocess.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip(),
                  dirty=subprocess.check_output(["git","-C",str(ROOT),"status","--porcelain","--untracked-files=no"],text=True),
                  loaded_confirmation=a.loaded_confirmation,device=a.device,bdf=a.bdf,
                  fpga_calls=0,fallback_calls=0,repeats=a.repeats)
    if a.export:
        manifest["export_manifest"]=json.loads((a.export/"experiment.json").read_text())
    manifest["source_sha256"]={str(p.relative_to(ROOT)):sha(p) for p in
        [Path(__file__),ROOT/"examples/llm/tiny_model.py",
         ROOT/"generators/fsa/python/fsa/attention_backend.py",
         ROOT/"generators/fsa/python/fsa/config.py",
         ROOT/"generators/fsa/python/fsa/kernel.py",
         ROOT/"generators/fsa/python/main.py",
         ROOT/"generators/fsa/python/fa_ref.py"]}
    def save():
        (a.out/"manifest.json").write_text(json.dumps(manifest,indent=2,allow_nan=False))
    save(); backend=None
    try:
        backend=FsaBackend(export=a.export,device=a.device,bdf=a.bdf,
                           loaded_confirmation=a.loaded_confirmation) if a.backend=="fpga" else ReferenceBackend(a.backend)
        rng=np.random.default_rng(123)
        results=[]
        if a.task=="attention":
            # Unequal lengths and alternating sizes exercise allocator lifetime.
            for index,(sq,sk) in enumerate(((16,16),(32,32),(64,64),(128,128),(256,256),(16,32),(32,16),(16,16))):
                folder=a.out/f"case{index}-{sq}x{sk}";folder.mkdir()
                arrays=[np.ascontiguousarray(rng.uniform(-0.5,0.5,(n,16)),dtype=np.float16)
                        for n in (sq,sk,sk)]
                for n,x in zip(("q","k","v"),arrays):np.save(folder/f"{n}.npy",x)
                ref=ReferenceBackend("easyfloat").attention(*arrays)
                standard=ReferenceBackend("torch").attention(*arrays)
                np.save(folder/"reference.npy",ref);np.save(folder/"torch.npy",standard)
                backend.attention(*arrays) # explicitly recorded warmup
                for repeat in range(a.repeats):
                    t=time.perf_counter();actual=backend.attention(*arrays);elapsed=time.perf_counter()-t
                    np.save(folder/f"actual-{repeat}.npy",actual)
                    record=dict(case=index,sq=sq,sk=sk,repeat=repeat,wall_s=elapsed,
                                vs_easyfloat=metrics(actual,ref),vs_torch=metrics(actual,standard))
                    results.append(record)
                    (folder/f"metrics-{repeat}.json").write_text(json.dumps(record,indent=2,allow_nan=False))
                    if not record["vs_easyfloat"]["finite"]:raise AssertionError("Nonfinite output")
                    if a.backend in ("easyfloat","fpga") and not record["vs_easyfloat"]["bitwise_equal"]:
                        raise AssertionError("PyEasyFloat bit mismatch; inspect saved arrays")
        else:
            model=TinyEncoder()
            tokens=torch.arange(16,dtype=torch.long)%32
            np.save(a.out/"tokens.npy",tokens.numpy())
            # Store generated weights for reproducibility, outside the repository.
            torch.save(model.state_dict(),a.out/"weights.pt")
            reference_trace=[]
            ref=model(tokens,ReferenceBackend("easyfloat"),reference_trace).numpy()
            standard=model(tokens,ReferenceBackend("torch")).numpy()
            np.save(a.out/"reference_logits.npy",ref);np.save(a.out/"torch_logits.npy",standard)
            backend_model_warmup=model(tokens,backend)
            for repeat in range(a.repeats):
                trace=[];t=time.perf_counter()
                actual=model(tokens,backend,trace).numpy();elapsed=time.perf_counter()-t
                np.save(a.out/f"logits-{repeat}.npy",actual)
                layer_checks=[]
                for index,event in enumerate(trace):
                    folder=a.out/f"repeat{repeat}-layer{event['layer']}-head{event['head']}";folder.mkdir()
                    for name in ("q","k","v","output"):np.save(folder/f"{name}.npy",event[name])
                    # Same-input per-head numerical comparison, outside timed forward.
                    same_input=ReferenceBackend("easyfloat").attention(event["q"],event["k"],event["v"])
                    np.save(folder/"reference.npy",same_input)
                    check=metrics(event["output"],same_input);layer_checks.append(check)
                record=dict(repeat=repeat,wall_s=elapsed,vs_easyfloat=metrics(actual,ref),
                            vs_torch=metrics(actual,standard),heads_vs_easyfloat=layer_checks,
                            predicted_class=int(actual.argmax()))
                results.append(record)
                (a.out/f"metrics-{repeat}.json").write_text(json.dumps(record,indent=2,allow_nan=False))
                if not record["vs_easyfloat"]["finite"]:raise AssertionError("Nonfinite logits")
                if a.backend in ("easyfloat","fpga") and (not record["vs_easyfloat"]["bitwise_equal"] or not all(x["bitwise_equal"] for x in layer_checks)):
                    raise AssertionError("Model/reference mismatch; no tolerance selected after observation")
        manifest.update(status="completed" if a.backend=="torch" else "passed",
                        numerical_acceptance="measured_only_no_torch_tolerance" if a.backend=="torch" else "bitwise_pyeasyfloat",fpga_calls=backend.fpga_calls,fallback_calls=backend.fallback_calls,
                        submitted_tasks=getattr(getattr(backend,"engine",None),"submitted_tasks",0),
                        calls=backend.records,results=results,
                        timing_summary=dict(median_s=statistics.median(r["wall_s"] for r in results),
                                            min_s=min(r["wall_s"] for r in results),max_s=max(r["wall_s"] for r in results)))
        if a.task=="attention":
            manifest["timing_summary"]={
                str(case):dict(median_s=statistics.median(r["wall_s"] for r in results if r["case"]==case),
                               min_s=min(r["wall_s"] for r in results if r["case"]==case),
                               max_s=max(r["wall_s"] for r in results if r["case"]==case))
                for case in range(8)}
        save()
        print(json.dumps({k:manifest[k] for k in ("status","semantics","fpga_calls","fallback_calls","timing_summary")},indent=2))
    except BaseException as e:
        manifest.update(status="failed",error=repr(e))
        if backend is not None:manifest.update(calls=backend.records,fpga_calls=backend.fpga_calls)
        save();traceback.print_exc();raise
    finally:
        if backend is not None:backend.close()
if __name__=="__main__":main()
