# Reproduce Llama Instruct acceptance on 151

This procedure uses the user-provided Instruct model, not the original base
checkpoint. Host source is frozen at `e8ff17ed`; the bitstream remains the
previously deployed standard-attention image. It does not build a new FPGA image.
For source-to-image reproduction see [source reproduction](source-reproduction.md).
All results must use fresh output names. No command programs or resets hardware.

## Inputs and environment

The deployed runtime is an archive of that commit. If recreating it from the
local Git repository, use `git archive e8ff17ed examples/standard_attention
generators/fsa/python/fsa/xdma_mmio.py` and extract in a new runtime directory.
Do not replace an existing runtime. The commit has not been pushed.

On 151:

```bash
export R=/home/zhangsi/ICT-FSA/standard-attention-runtime-e8ff17ed
export PY=/home/zhangsi/ICT-FSA/ict-fsa-a150-llm-attempt01/source/generators/fsa/python/.venv/bin/python
export PYTHONPATH=/home/zhangsi/ICT-FSA/standard-attention-runtime-cb5c4d3f/model-packages-attempt02
export SNAP=/home/zhangsi/ICT-FSA/model-snapshots/Llama-3.2-1B/models--meta-llama--Llama-3.2-1B-Instruct/snapshots/9213176726f574b556790deb65791e0c5aa438b6
export BIT=/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238/bits-experimental01/STANDARD-ATTENTION-A150-APB100_EXPERIMENTAL.bit
cd "$R"
"$PY" -c 'import torch,transformers; print(torch.__version__, transformers.__version__)'
```

Recorded versions: Torch2.6.0+cu124, Transformers4.51.3; computation here uses CPU
FP32 with four threads. CUDA availability does not establish GPU participation.
The model lock validates all immediate snapshot file names and SHA256 values.

## Software numerical gate

This accesses no board. The pinned template inserts role markers/BOS, uses fixed
`date_string="26 Jul 2024"`, and appends the assistant generation prefix.

```bash
"$PY" -u examples/standard_attention/run_pretrained_emulation.py \
  --model llama-instruct --snapshot "$SNAP" \
  --prompt 'What is the capital of France? Answer briefly.' --chat-template \
  --new-tokens 4 --threads 4 --out software-chat-REPLACE-WITH-FRESH-NAME
```

Compare native, emulated teacher-forced and emulated free token IDs; inspect
saved logits and per-layer calls. A completed command alone is not a quality
pass. Four fixed output tokens test a trajectory, not a complete conversation.

## Actual FPGA gate

Only execute after operator confirmation that the stated image is loaded and
xdma0/18:00.0 plus workspace0..24576 are exclusively reserved. File hashes and
capability checks cannot authenticate the running image. Do not run while the
serialized acceptance driver or any other board task is active.

```bash
readlink -f /sys/class/xdma/xdma0_user/device
fuser /dev/xdma0_user /dev/xdma0_h2c_0 /dev/xdma0_c2h_0
sha256sum "$BIT"
```

Expected bit SHA256:
`91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43`.

```bash
"$PY" -u examples/standard_attention/run_pretrained_fpga.py \
  --model llama-instruct --snapshot "$SNAP" \
  --prompt 'What is the capital of France? Answer briefly.' --chat-template \
  --new-tokens 4 --threads 4 --out board-chat-full-REPLACE-WITH-FRESH-NAME \
  --bitstream "$BIT" \
  --confirm-loaded-bit-sha256 91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43 \
  --exclusive-device-and-workspace --device xdma0 --bdf 0000:18:00.0 \
  --workspace-base 0 --mmio-module "$R/generators/fsa/python/fsa/xdma_mmio.py"
```

For paired scheduling, repeat serially with another fresh output and
`--causal-prefix`, then run:

```bash
"$PY" examples/standard_attention/compare_prefix_model.py \
  --full board-chat-full-REPLACE-WITH-FRESH-NAME \
  --prefix board-chat-prefix-REPLACE-WITH-FRESH-NAME
```

Raw completion omits `--chat-template`; keep this mode equal in a comparison.
For repeated performance add `--benchmark-pairs 10 --benchmark-warmups 3` to
both matched runs. This records one session-cold pair, three warmup pairs and ten
measured CPU/FPGA pairs, alternating execution order within pairs. Check using
`compare_prefix_benchmark.py --full ... --prefix ...` after both complete.
Throughput is total generated tokens divided by total measured request time;
TTFT/ITL/TPOT and percentile request time have separate definitions. Ten requests
are descriptive measurements, not a tail-latency SLA. Model load, tokenization,
text decoding and service queueing are outside the request timer. No hardware
cycles or bubble percentage are available here; host polling wait is not pure
hardware execution time.

## Outputs and failure handling

Preserve `provenance.json`, `summary.json`, `calls.json`, `logits.pt`, console log
and, when benchmarking, `benchmark/samples.jsonl`. Review source/MMIO/model hashes,
finite saved logits and matching token trajectories. Each four-output Llama
trajectory must contain64 layer dispatches. Expected tile/byte counts depend on
actual token length and scheduler and are checked by the paired checker.

On any fault preserve the failed directory and stop using the device/workspace.
No automatic reset/retry/fallback is implemented. Process exit or closing a file
descriptor does not establish outstanding AXI/DMA cancellation. See
[exception/reset coverage](exception-reset-coverage.md) for the physical recovery
boundary and [current Llama acceptance](llama-instruct-acceptance.md) for results.

## Plan the remaining finite numerical matrix

`plan_llama_extension.py` generates ten explicit full/prefix commands:32-input
16-output decode,45-input16-output fixed-date chat, and256/512/1024-input
four-output contexts. It reads/validates model and image files and tokenizer;
it never opens the device or executes a command. The planner itself was added
after the frozen runtime pin; use its current checked-out source path with the
frozen `--runtime` below. Do not modify the runtime in place.

```bash
# TOOLS is a separate checkout containing plan_llama_extension.py.
"$PY" "$TOOLS/examples/standard_attention/plan_llama_extension.py" \
  --runtime "$R" --snapshot "$SNAP" --bitstream "$BIT" \
  --python "$PY" --results-root "$R/extension-results-FRESH-NAME" \
  --device xdma0 --bdf 0000:18:00.0 \
  --bit-sha256 91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43 \
  --out "$R/extension-plan-FRESH-NAME.json"
```

Before execution finish and independently audit the current32/128 repeated
performance runs. Verify planned runtime source hashes, token IDs and budgets.
Execute generated command lists serially without shell interpolation, stop on
failure/divergence, then review both modes with `compare_prefix_model.py`.
All budgets are per trajectory; teacher-forced plus free doubles transfers.
The largest paired context requires approximately51.3GiB upload. Do not
substitute a smaller workload and claim the1024-input gate has passed.

## Execute a reviewed extension plan

The separate tool `run_llama_extension.py` checks the finite matrix, fresh output
paths and source hashes, then recomputes the32/128 repeated prerequisite reviews
from raw samples/logits. Without `--execute` it never starts a subprocess or
opens the device. This check will fail while the128-token results are incomplete.

```bash
"$PY" "$TOOLS/examples/standard_attention/run_llama_extension.py" \
  --plan "$R/extension-plan-FRESH-NAME.json" --benchmark-root "$R" \
  --review-out "$R/extension-preflight-FRESH-NAME.json"
# Only after preflight succeeds and the current board worker has exited:
"$PY" -u "$TOOLS/examples/standard_attention/run_llama_extension.py" \
  --plan "$R/extension-plan-FRESH-NAME.json" --benchmark-root "$R" \
  --review-out "$R/extension-execution-FRESH-NAME.json" --execute
```

Use distinct fresh preflight/execution review names. New16-token decode/chat
trajectories first pass software emulation. Each board case is then checked
against its prompt IDs and exact dispatch/tile/byte budget; each completed
full/prefix pair must pass saved-logit comparison before the next pair starts.
Any error/interrupt records failed status and stops without reset, retry or
software fallback. Executor admission/failure tests use mocked comparisons and
model subprocesses; they do not establish real board failure recovery.

The planner preserves the absolute virtual-environment Python entrypoint; it
does not resolve its interpreter symlink to base Python. Resolving that symlink
would bypass the venv site-packages. A focused regression checks this with a
real filesystem symlink; planner/executor checks remain software-only.

## Frozen extension tools transfer

The planner/executor are frozen at `7104ff5e` (separate from measured model
runtime `e8ff17ed`). The source-only archive was inspected for75 safe entries,
without symlinks, weights or build results. Recreate it from the local repository:

```bash
git archive --format=tar --output=/tmp/llama-extension-tools-7104ff5e.tar \
  7104ff5e examples/standard_attention
sha256sum /tmp/llama-extension-tools-7104ff5e.tar
```

Expected archive SHA256:
`d22bb033ef6f2b4f56656a9020afa91e84edf1280fad9fe6707fdb6fecfc0030`.
Transfer/extract into a new tools directory, set `TOOLS` to that directory;
never extract over the running runtime. [Per-file manifest](evidence/llama-extension-delivery01/package.json).
The full host suite at this source pin passes114 tests;
[record](evidence/llama-extension-delivery01/review.json). Physical fault/reset
recovery is still a separate unverified boundary.

### Progress-record correction for future tool versions

The currently running frozen7104ff5e executor writes its aggregate review after
a complete pair, so before the first pair finishes it can still show
`prerequisites_checked`/`device_access=false` while its board child is running.
Treat that as stale progress, not proof of no device use. Inspect actual parent/
child processes, console phase logs and per-case files. Its terminal/pair checks
remain separate from this recording delay.

The corrected current source writes `running` and the active software/board
phase before each subprocess; possible device access is recorded before board
launch and retained after failure. This conservative flag does not prove FPGA
completion; per-case traces do. Focused tests pass and the new progress test
fails the old version for the intended reason.
[Review](evidence/llama-executor-progress-fix01/review.json).
This fix is local only and has not been applied over the running frozen tools.
