"""Run actual fresh RTL simulator and assert bitwise equality with PyEasyFloat."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'generators/fsa/python'))
import numpy as np
import fsa as F
from main import scaled_dot_product_attention, ref_pyeasyfloat

p = argparse.ArgumentParser()
p.add_argument('--binary', required=True)
p.add_argument('--config', required=True)
p.add_argument('--out', required=True)
p.add_argument('--seq', required=True, type=int)
p.add_argument('--max-cycles', type=int, default=1000000)
p.add_argument('--serialize-output-store', action='store_true')
args = p.parse_args()
if os.environ.get("FSA_SIM_FETCH_PRELOAD") not in (None, "1"):
    p.error("FSA_SIM_FETCH_PRELOAD must be unset or 1")
if os.environ.get("FSA_SIM_TASKS", "1") not in tuple(map(str, range(1,9))):
    p.error("FSA_SIM_TASKS must be 1..8")
if args.max_cycles <= 0 or args.seq <= 0:
    p.error("seq and max-cycles must be positive")
F.init(args.config)
cfg = F.get_config()
np.random.seed(0)
q, k, v = [np.random.rand(args.seq, cfg.sa_rows).astype(np.float16) for _ in range(3)]
class FetchSimulator(F.VerilatorSimulator):
    def dump_mem_elf(self, filename, tensors):
        from fsa.utils import ElfWriter
        import os
        segments = [(x.data_ptr, x.size, x.data) for x in tensors if x.data is not None]
        if os.environ.get("FSA_SIM_FETCH") == "1" and os.environ.get("FSA_SIM_FETCH_PRELOAD") == "1":
            image = (Path(self.output_dir) / "inst.bin").read_bytes()
            image += bytes((-len(image)) % 32)
            base = 0x8f000000
            assert all(x.data_ptr+x.size <= base or x.data_ptr >= base+len(image) for x in tensors)
            cfg = F.get_config()
            assert cfg.mem_base <= base and base+len(image) <= cfg.mem_base+cfg.mem_size
            segments.append((base, len(image), np.frombuffer(image, dtype=np.uint8)))
        ElfWriter(segments, F.get_config().mem_align).write_elf(filename)

engine = FetchSimulator(
    args.binary, output_dir=args.out, max_cycles=args.max_cycles,
    dram_sim_ini_dir=str(root / 'generators/testchipip/src/main/resources/dramsim2_ini'),
)
result = engine.execute(scaled_dot_product_attention(
    F.from_numpy(q), F.from_numpy(k), F.from_numpy(v.T), cfg.sa_rows, cfg.sa_cols,
    serialize_output_store=args.serialize_output_store))
actual = np.ascontiguousarray(F.to_numpy(result).T)
expected = np.ascontiguousarray(ref_pyeasyfloat(q, k, v, cfg.sa_rows, cfg.sa_cols, False))
np.save(Path(args.out) / 'actual.npy', actual)
np.save(Path(args.out) / 'expected.npy', expected)
equal = bool(np.array_equal(actual.view(np.uint32), expected.view(np.uint32)))
summary = dict(bitwise_equal=equal, repeated_tasks=int(os.environ.get("FSA_SIM_TASKS", "1")), shape=list(actual.shape),
               serialize_output_store=args.serialize_output_store,
               instruction_mode="fetch" if os.environ.get("FSA_SIM_FETCH") == "1" else "mmio",
               instruction_transport="elf_preload" if os.environ.get("FSA_SIM_FETCH") == "1" and os.environ.get("FSA_SIM_FETCH_PRELOAD") == "1" else "tsi",
               board_performance_evidence=False,
               actual_sha256=hashlib.sha256(actual.tobytes()).hexdigest(),
               expected_sha256=hashlib.sha256(expected.tobytes()).hexdigest(),
               seed=0, seq=args.seq)
(Path(args.out) / 'result.json').write_text(json.dumps(summary, indent=2))
print(json.dumps(summary, indent=2))
if not equal:
    raise SystemExit('FAIL: FSA differs bitwise from PyEasyFloat')
