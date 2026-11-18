#!/usr/bin/env python3
"""Compare unchanged FPGA execution with legacy, fast, and cached host preparation."""
import argparse
import json
import os
import platform
from pathlib import Path
import statistics
import subprocess
import sys
import time

from run import ROOT, FsaBackend, ReferenceBackend, TinyEncoder, metrics, np, torch, sha

MODES = {"legacy": (0, "legacy"), "fast_uncached": (0, "fast"), "cached_fast": (8, "fast")}


def summary(values):
    return dict(median_s=statistics.median(values), min_s=min(values), max_s=max(values))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--export", type=Path, required=True)
    p.add_argument("--device", required=True)
    p.add_argument("--bdf", required=True)
    p.add_argument("--loaded-confirmation", required=True)
    p.add_argument("--seqs", type=int, nargs="+", default=[16, 64, 128, 256])
    p.add_argument("--repeats", type=int, default=5)
    p.add_argument("--prepare-first", action="store_true", help="Explicit prepare before cached_fast; reported separately, never hidden")
    p.add_argument("--task", choices=["attention", "model"], default="attention")
    p.add_argument("--reference", choices=["easyfloat", "legacy-only"], default="easyfloat")
    a = p.parse_args()
    if a.repeats < 1 or any(n < 16 or n > 1024 or n % 16 for n in a.seqs):
        p.error("positive repeats and seq multiples of 16 in [16,1024] required")
    if a.task == "model" and any(n > 256 for n in a.seqs):
        p.error("model supports up to 256 tokens")
    a.out.mkdir(parents=True, exist_ok=False)
    manifest = dict(status="started", argv=sys.argv, reference=a.reference,
                    task=a.task, semantics="noncausal", modes=MODES,
                    loaded_confirmation=a.loaded_confirmation, device=a.device, bdf=a.bdf,
                    source_commit=subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
                    source_status=subprocess.check_output(["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no"], text=True),
                    results=[], fpga_calls=0, fallback_calls=0,
                    python=platform.python_version(), interpreter=sys.executable,
                    numpy=np.__version__, torch=torch.__version__,
                    threads={k: os.environ.get(k) for k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS")},
                    export_manifest=json.loads((a.export / "experiment.json").read_text()))
    paths = [Path(__file__), ROOT / "generators/fsa/python/fsa/attention_backend.py", ROOT / "examples/llm/tiny_model.py"]
    paths += list((ROOT / "generators/fsa/python/fsa").glob("*plan*.py"))
    paths += list((ROOT / "generators/fsa/python/fsa").glob("*encod*.py"))
    manifest["source_sha256"] = {str(x.relative_to(ROOT)): sha(x) for x in paths}
    def save():
        (a.out / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False))
    save()
    rng = np.random.default_rng(123)
    try:
        for n in a.seqs:
            folder = a.out / f"seq{n}"
            folder.mkdir()
            if a.task == "attention":
                trials = [[np.ascontiguousarray(rng.uniform(-.5, .5, (n, 16)), dtype=np.float16) for _ in range(3)] for _ in range(a.repeats + 1)]
                for trial, arrays in enumerate(trials):
                    for name, x in zip(("q", "k", "v"), arrays):
                        np.save(folder / f"{name}-{trial}.npy", x)
                def call(b, trial): return b.attention(*trials[trial])
            else:
                model = TinyEncoder()
                tokens = [(torch.arange(n) + trial) % 32 for trial in range(a.repeats + 1)]
                torch.save(model.state_dict(), folder / "weights.pt")
                for trial, token in enumerate(tokens):
                    np.save(folder / f"tokens-{trial}.npy", token.numpy())
                def call(b, trial): return model(tokens[trial], b).numpy()
            refs = [call(ReferenceBackend("easyfloat"), trial) for trial in range(a.repeats + 1)] if a.reference == "easyfloat" else None
            if refs is not None:
                for trial, ref in enumerate(refs): np.save(folder / f"reference-{trial}.npy", ref)
            legacy = {}
            for name, (capacity, encoder) in MODES.items():
                entry = dict(seq=n, mode=name, measurements=[], prepare_s=None)
                manifest["results"].append(entry)
                backend = None
                try:
                    backend = FsaBackend(export=a.export, device=a.device, bdf=a.bdf,
                                         loaded_confirmation=a.loaded_confirmation,
                                         cache_capacity=capacity, encoder=encoder)
                    if a.prepare_first and name == "cached_fast":
                        start = time.perf_counter()
                        plan = backend.prepare(n, n)
                        entry["prepare_s"] = time.perf_counter() - start
                        entry["prepare_build_s"] = plan.build_s
                        entry["prepare_encode_s"] = plan.encode_s
                    # New backend per shape/mode: cold includes compilation unless explicit prepare.
                    # The following five calls measure automatic cache use, not hidden setup.
                    for repeat in range(a.repeats + 1):
                        start = time.perf_counter()
                        actual = call(backend, repeat)
                        elapsed = time.perf_counter() - start
                        np.save(folder / f"{name}-{repeat}.npy", actual)
                        if name == "legacy": legacy[repeat] = actual.copy()
                        check = metrics(actual, legacy[repeat])
                        refcheck = metrics(actual, refs[repeat]) if refs is not None else None
                        entry["measurements"].append(dict(kind=("prepared_first" if a.prepare_first and name == "cached_fast" else "cold") if repeat == 0 else "warm",
                            repeat=repeat, wall_s=elapsed, vs_legacy=check, vs_easyfloat=refcheck))
                        if not check["finite"] or not check["bitwise_equal"]:
                            raise AssertionError("Legacy FPGA output mismatch")
                        if refcheck and (not refcheck["finite"] or not refcheck["bitwise_equal"]):
                            raise AssertionError("PyEasyFloat bitwise mismatch")
                    entry["warm_summary"] = summary([x["wall_s"] for x in entry["measurements"][1:]])
                    entry["cache_info"] = backend.cache_info()
                    entry["calls"] = backend.records
                    entry["status"] = "passed"
                finally:
                    if backend is not None:
                        entry["calls"] = backend.records
                        manifest["fpga_calls"] += backend.fpga_calls
                        manifest["fallback_calls"] += backend.fallback_calls
                        backend.close()
                    save()
                print(n, name, entry["warm_summary"], flush=True)
        manifest["status"] = "passed"
    except BaseException as exc:
        manifest.update(status="failed", error=repr(exc))
        raise
    finally:
        save()


if __name__ == "__main__":
    main()
