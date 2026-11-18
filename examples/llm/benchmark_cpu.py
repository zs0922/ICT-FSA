#!/usr/bin/env python3
"""CPU comparison using saved plan-benchmark inputs and weights; no FPGA access."""
import argparse
import json
import platform
import statistics
import time
from pathlib import Path
from run import ReferenceBackend, TinyEncoder, metrics, np, torch


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runs', type=Path, nargs='+', required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--threads', type=int, default=1)
    p.add_argument('--rounds', type=int, default=5)
    a = p.parse_args()
    if min(a.threads, a.rounds) < 1:
        p.error('positive threads/rounds required')
    a.out.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(a.threads)
    torch.set_num_interop_threads(1)
    report = dict(status='started', cpu=platform.processor(), cpuinfo=Path('/proc/cpuinfo').read_text().split('\n\n')[0],
                  torch=torch.__version__, threads=torch.get_num_threads(), rounds=a.rounds,
                  semantics='FP16 inputs, CPU FP32 SDPA, noncausal; no FPGA access', rows=[])
    for run in a.runs:
        manifest = json.loads((run/'manifest.json').read_text())
        assert manifest['status'] == 'passed'
        for entry in manifest['results']:
            if entry['mode'] != 'cached_fast':
                continue
            n = entry['seq']; folder = run/f'seq{n}'
            backend = ReferenceBackend('torch')
            if manifest['task'] == 'attention':
                inputs = [[np.load(folder/f'{name}-{i}.npy') for name in ('q','k','v')] for i in range(6)]
                def call(i): return backend.attention(*inputs[i])
            else:
                model = TinyEncoder()
                model.load_state_dict(torch.load(folder/'weights.pt', map_location='cpu', weights_only=True))
                tokens = [torch.from_numpy(np.load(folder/f'tokens-{i}.npy')) for i in range(6)]
                def call(i): return model(tokens[i], backend).numpy()
            start = time.perf_counter(); call(0); cold = time.perf_counter()-start
            samples = []; checks = []
            for repeat in range(a.rounds):
                for i in range(1, 6):
                    start = time.perf_counter(); output = call(i); samples.append(time.perf_counter()-start)
                    if repeat == 0:
                        checks.append(metrics(np.load(folder/f'cached_fast-{i}.npy'), output))
                        np.save(a.out/f"{manifest['task']}-{n}-cpu-{i}.npy", output)
            cpu_ms = statistics.median(samples)*1000
            fpga_ms = entry['warm_summary']['median_s']*1000
            report['rows'].append(dict(task=manifest['task'], seq=n, source_results=str(run),
                cpu_cold_ms=cold*1000, cpu_ms=cpu_ms, cpu_min_ms=min(samples)*1000,
                cpu_max_ms=max(samples)*1000, cpu_samples_s=samples, fpga_previous_ms=fpga_ms,
                fpga_over_cpu=fpga_ms/cpu_ms, fpga_vs_cpu=checks))
            print(manifest['task'], n, 'CPU ms', cpu_ms, 'FPGA previous ms', fpga_ms, flush=True)
    report['status'] = 'completed'
    (a.out/'manifest.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')


if __name__ == '__main__': main()
