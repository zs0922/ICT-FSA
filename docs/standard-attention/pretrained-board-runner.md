# Pinned-model board execution entry (hardware acceptance pending)

`examples/standard_attention/run_pretrained_fpga.py` connects the pinned
Transformers adapter to the persistent XDMA transport. It never programs the
board, changes a reset, clears another task's status, retries a failed task,
or falls back to CPU attention. Native eager CPU inference is an explicitly
separate reference trajectory; it is not substituted for failing FPGA calls.

Do not run this against the historical d16 A150/IFETCH image. The new standard
attention image requires successful physical acceptance and operator programming.
No suitable newly accepted image exists at this checkpoint. The script checks
SA01 capability/version/idle before DMA, but those registers identify the ABI,
not the exact loaded bitstream. A matching file hash also cannot authenticate
what is loaded; the operator must confirm the actual programmed image and
exclusive use of both the device and the 24KiB workspace.

The default is `--model qwen3`. The explicit `--model deepseek-qwen` selects
[the independently pinned DeepSeek snapshot](deepseek-pretrained-review.md),
revision `ad9f0ae0864d7fbcd1cd905e3c6c5b069cc8b562`. For that experiment, replace
SNAPSHOT and OUT below and add `--model deepseek-qwen` to both dry-run and hardware
commands. Both models remain pending actual board acceptance; the selector does
not relax image, exclusive-workspace, file-hash, numerical-policy or no-fallback
requirements. Llama pretrained access/acceptance remains outstanding.

After those prerequisites, set the explicit paths on the board server:

```bash
export SRC=/absolute/path/to/a150-standard-attention
export PYTHON=/absolute/path/to/transformers-4.51.3-environment/bin/python
export SNAPSHOT=/absolute/path/to/snapshots/c1899de289a04d12100db370d81485cdf75e47ca
export BIT=/absolute/path/to/accepted-standard-attention.bit
export DEVICE=xdma0
export BDF=0000:18:00.0
export OUT=/absolute/path/to/new-qwen-board-attempt
export BIT_SHA256=$(sha256sum "$BIT" | cut -d ' ' -f1)
```

`DEVICE` and `BDF` are examples: use the actual mapping after programming.
Use the Python environment from `pretrained-comparison.md` (Transformers 4.51.3,
CPU float32 model, explicit QK FP16/V FP32/flush-subnormal policy). Snapshot
weights, full model/generation configuration and tokenizer files are SHA256 pinned; no model is downloaded by this runner.

First validate the files and load the model without opening hardware:

```bash
"$PYTHON" "$SRC/examples/standard_attention/run_pretrained_fpga.py" \
  --snapshot "$SNAPSHOT" --out "${OUT}-dry" \
  --bitstream "$BIT" --confirm-loaded-bit-sha256 "$BIT_SHA256" \
  --exclusive-device-and-workspace --device "$DEVICE" --bdf "$BDF" \
  --mmio-module "$SRC/generators/fsa/python/fsa/xdma_mmio.py" \
  --workspace-base 0 --new-tokens 4 --threads 4 --dry-run
```

Once the image/ownership prerequisites actually hold, repeat with a fresh output
path and without `--dry-run`. Use `sudo` before the absolute Python path only if
the device permissions require it. Shell expansion supplies the arguments; no
blanket `sudo -E` is needed. Workspace `[0,24576)` must not be used by another
client. This is a serial correctness baseline, not the optimized d16 IFETCH path.

The run performs native CPU greedy generation, FPGA teacher-forced evaluation
on the same token context, then separate FPGA free generation with a fresh model
KV cache. One hardware session and workspace are reused throughout. For four
tokens the 28-layer model must dispatch exactly 112 attention calls per FPGA
trajectory. Missing dispatches, unfinished tile counts or non-XDMA trace labels
raise errors. There is no retrospective numerical PASS threshold: compare
saved logits, same-context errors and generated tokens, then conduct broader
quality evaluation before claiming model support.

Preserve these outputs:

- `provenance.json`: fixed model hashes, versions, explicit device/workspace,
  operator-confirmed bit hash and the fact that loaded image is not authenticated.
- `calls.json`: per-layer lengths, FTZ counts, per-head jobs, bytes and timing.
- `summary.json`: CPU/FPGA model-call and request wall times, same-context logits error,
  teacher/free tokens, completed tile counts, or failure/recovery information.
- `logits.pt`: successful trajectories' final-position logits at each step.

`control_wait_seconds` includes host polling; it is **not** hardware execution
latency. The runner intentionally reports hardware execution seconds as null.
The first model call is prefill and subsequent calls are decode. These timings
exclude model loading/tokenization and have no warm-up/repetition protocol, so
this smoke measurement alone cannot establish a fair CPU speedup or TTFT claim.
After a failure, closing file handles does not cancel DMA: retain the workspace
reservation until coordinated quiescence is established; do not blindly retry.

Software acceptance: 58 tests pass, including native/adapter prefill+decode,
refusal of software-emulated records as hardware evidence, missing-completion
checks, and persistence/close on runner failure. No board was accessed by tests.


Preflight follow-up: the real pinned pretrained snapshot loads successfully in
`--dry-run`, with a mocked transport constructor that would fail if called.
There were zero transport constructions. A clearly labelled non-bitstream test
fixture was used solely for the artifact-hash argument; this does not establish
any loaded image or usable bitstream. Evidence is in
`evidence/pretrained-board-preflight`. Both config and tokenizer tampering now
fail hash validation, even when structural dimensions still match. The output
provenance also hashes backend/adapter/transport/packing sources and the selected
MMIO module. Dry run writes an explicit zero-device-access summary.

The DeepSeek selector passes the full 61-test software suite and a dry-run with
the real pinned weights, an explicitly non-bitstream fixture and a transport mock
that raises on any device open. Device opens remain zero. Evidence:
`evidence/deepseek-board-preflight`; this is preflight only, not FPGA proof.

Request timing follow-up: `summary.json/request_timings` now records native,
teacher-forced and free trajectories separately. `request_seconds` runs from
already-tokenized input to final greedy token selection, including host gaps and
logit handling; `ttft_seconds` ends at first token selection. Later token
intervals are recorded individually. Generated tokens/s uses the complete
request interval, including prefill, not the sum of attention timings. Loading,
tokenization and final text decoding are excluded explicitly. Teacher-forced
rates are labelled and are not free-generation throughput. Hardware execution
seconds remain null and `fair_benchmark` remains false: this is still a single
smoke run without warmups/repetitions. Follow PLAN.md G7 before claiming speedup.

Nine focused runner tests pass, including a deterministic clock fixture that
separates model-call time from host gaps and checks the one-token boundary.
Evidence: `evidence/request-timing`. No device was accessed.
