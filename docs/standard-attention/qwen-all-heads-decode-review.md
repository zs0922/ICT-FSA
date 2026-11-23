# Real Qwen all-head prefill/decode replay — in progress

The capture tool now supports `--steps` and `--all-heads`, preserving selected
worst-range-head/single-prefill defaults. Full snapshot files are checked against
the pinned Qwen3 lock before inference. The current run captures every query
head in all 28 layers for a 5-token prefill followed by three cached decode calls:
1,792 cases (28 layers x 16 query heads x 4 calls), d128, GQA with eight KV heads.
The software-emulated model trajectory generates IDs `[12095,13,576,6722]`.
Maximum visible score range in captures is 24.1229057.

Each case stores post-RoPE, post-FP16-QK/FP32-V/FTZ operands and absolute query
position/KV length. The RTL runner validates ordering, dimensions, head-to-KV
mapping and input hashes before replay; the C++ fixture uses each descriptor's
query base/end rather than treating decode as prefill. Each case is a fresh
attention task with the full current KV supplied, matching the host backend's
recompute strategy. Cases share the hardware simulation instance and its
START/STATUS/ACK interface, but no hardware KV residency is claimed.

The staged package `/tmp/fsa-package-softmax-staged-01` is replaying at
`/tmp/fsa-captured-attention.Aj2vQ9`. Initial cases pass the unchanged arithmetic
oracle and true-exp tolerance; the full 1,792-case run is **not yet accepted**.
No final maximum error, cycle count or board performance is available yet.

This extends real-input coverage across all heads and decode positions, but
model layers and generation still execute through the CPU protocol emulator
while capturing. RTL outputs are checked per case and do not feed subsequent
model layers. This is not closed-loop model-on-RTL or model-on-FPGA inference.

Reproduce with the pinned Python environment and snapshot:

```bash
python examples/standard_attention/capture_pretrained_qkv.py \
  --snapshot /path/to/snapshots/c1899de289a04d12100db370d81485cdf75e47ca \
  --out /tmp/new-qwen-all-head-captures --steps 4 --all-heads
bash prototypes/standard_attention/run_captured_attention.sh \
  /path/to/verified-staged-package /tmp/new-qwen-all-head-captures
```

Capture evidence, model/input hashes and local archive identity are stored in
`evidence/qwen-all-heads-decode`. Raw captures and the archive are preserved under
`/tmp/fsa-qwen3-all-heads-decode02` and its `.tar.gz`; the small capture manifest
is versioned. The prior selected-head capture/results are unchanged.
