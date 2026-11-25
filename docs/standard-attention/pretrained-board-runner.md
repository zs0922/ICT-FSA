# Pinned-model board execution entry

`examples/standard_attention/run_pretrained_fpga.py` connects the pinned
Transformers adapter to the persistent XDMA transport. It never programs the
board, changes a reset, clears another task's status, retries a failed task,
or falls back to CPU attention. Native eager CPU inference is an explicitly
separate reference trajectory; it is not substituted for failing FPGA calls.

Do not run this against the historical d16 A150/IFETCH image. The new standard
attention image requires successful physical acceptance and operator programming.
The experimental SA01 image and its bounded review are now available via
[the151 handoff](board-handoff-151.md); bounded actual attention/model board results are recorded in [board-results-151.md](board-results-151.md); production recovery and broader quality remain pending. The script checks
SA01 capability/version/idle before DMA, but those registers identify the ABI,
not the exact loaded bitstream. A matching file hash also cannot authenticate
what is loaded; the operator must confirm the actual programmed image and
exclusive use of both the device and the 24KiB workspace.

The default is `--model qwen3`. The explicit `--model deepseek-qwen` selects
[the independently pinned DeepSeek snapshot](deepseek-pretrained-review.md),
revision `ad9f0ae0864d7fbcd1cd905e3c6c5b069cc8b562`. For that experiment, replace
SNAPSHOT and OUT below and add `--model deepseek-qwen` to both dry-run and hardware
commands. Both models have actual short-trajectory FPGA evidence; the selector does
not relax image, exclusive-workspace, file-hash, numerical-policy or no-fallback
requirements. User-provided Llama Instruct now has its own pinned selector and
actual software/FPGA acceptance; it is distinct from the inaccessible base
checkpoint. Use `--model llama-instruct`, the Instruct snapshot and
[concrete Llama commands](llama-instruct-reproduction.md).

| Selector | Pinned model | Layers | Q/KV heads | Head dimension | Four-output attention calls per FPGA trajectory |
|---|---|---:|---:|---:|---:|
| `qwen3` | Qwen3-0.6B | 28 | 16/8 | 128 | 112 |
| `deepseek-qwen` | DeepSeek-R1-Distill-Qwen-1.5B | 28 | 12/2 | 128 | 112 |
| `llama-instruct` | Llama-3.2-1B-Instruct | 16 | 32/8 | 64 | 64 |

Expected layer calls are layers × generated tokens;16-output Llama requires256
calls, not448. Head/tile/byte counts additionally depend on actual input length
and schedule. [Llama results](llama-instruct-acceptance.md) and
[performance](llama-instruct-performance.md) preserve this model's evidence.
These fixed-token trajectories do not establish EOS-aware serving, broad
instruction-following quality, padding or arbitrary-mask support.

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

Before loading a pretrained model, run the dedicated attention bring-up entry
using the same variables above. It reuses one transport/backend across eight
cases: d16/d64/d128 causal17-token prefill with tails; single-query decode with
33 KV tokens; unequal noncausal Q/KV lengths; and empty KV. It uses exact binary
fraction inputs and an independent FP64 true-softmax reference. Maximum
`abs(output-reference)/(1+abs(reference))` must be at most0.002 (the existing
independent RTL checker limit). This bounded smoke is not general model quality
or performance acceptance.

```bash
"$PYTHON" "$SRC/examples/standard_attention/run_board_attention.py" \
  --bitstream "$BIT" --confirm-loaded-bit-sha256 "$BIT_SHA256" \
  --exclusive-device-and-workspace --device "$DEVICE" --bdf "$BDF" \
  --mmio-module "$SRC/generators/fsa/python/fsa/xdma_mmio.py" \
  --workspace-base 0 --out "${OUT}-attention-dry" --dry-run
```

The dry run opens no device and cannot verify its mapping or programmed image.
Only after the manual-image/ownership prerequisites hold, repeat with output
`${OUT}-attention` and without `--dry-run`. Preserve `provenance.json`,
`inputs.pt`, `outputs.pt`, `cases.json` and `summary.json`. Every case must have
matching expected/submitted/completed tile counts and XDMA execution labeling.
Failure stops the suite without reset/retry; the workspace remains reserved
until quiescence is established. Do not immediately run the model after a failed
attention case. The software runner tests exercise this failure behavior and
reject emulated records as board evidence; they make zero actual device accesses.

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

## Repeated request measurements

After the new SA01 image has passed attention correctness and the existing
operator/image/device preflight, add these options to the documented board-run
command:

```bash
--benchmark-pairs 10 --benchmark-warmups 3
```

The protocol has completed on the board for the six-case frozen baseline and
prepared-GQA candidate; see [current baseline](baseline-snapshot-20261124.md).
The default remains disabled. This is expensive: each backend runs one first
session request, three warmups and ten measured requests, followed by the
existing native/teacher-forced/free correctness trajectories. Use a fresh output
directory and an otherwise idle host. The first-session label does not mean OS
page caches were flushed or the board was power-cycled. Model loading and
transport opening happen before these measurements.

The same loaded model, transport and hardware workspace are reused. Each
`trajectory` starts with a fresh model KV cache. Measured pairs alternate
native→FPGA and FPGA→native. CPU is the pinned float32 eager model; FPGA uses
explicit FP16-QK/FP32-V FTZ, so this is a mixed-precision comparison. The prompt,
thread count, weights and source hashes are retained in provenance. Each sample
records its generated IDs, request/TTFT/inter-token timing, model-call times,
and complete per-attention dispatch accounting. CPU does not use the adapter.

`benchmark/samples.jsonl` is flushed after every request, including a failed
request. Failed FPGA calls are additionally preserved in
`benchmark-failed-calls.json`; the run raises immediately without retry/reset or
CPU fallback. `benchmark/summary.json` exists only after the full protocol
completes. Individual samples and the summary deliberately do not assert fair
performance acceptance: numerical agreement, prompt/dtype interpretation and
host contention still require review. Hardware execution seconds remain null;
MMIO wait time is not a hardware cycle count. JSON serialization happens after
the recorded request interval. Raw samples are retained rather than reporting
an unreviewed aggregate speedup.

Software validation: `test_benchmark_requests` covers exact request counts,
alternating measured order, output preservation, failure persistence/no retry,
and invalid counts. Combined with existing board-runner tests, 12 tests pass;
this uses no FPGA and does not validate real device performance.

The runner-level failure test exercises both normal and benchmark modes using
a real small random Qwen model with a deliberately non-XDMA software transport.
Both must reject it as board evidence. In benchmark mode the first CPU request
is retained, the first FPGA-labelled request fails accounting, partial dispatch
records survive, no warmup/measurement is attempted, no completed benchmark
summary is written, and the transport closes. This extends the helper-level
failure test through the actual command entry point; 12 tests still pass with
both integration subcases. Evidence: `request-benchmark-protocol/integrated-failure-tests.log`.

The successful entry-point integration fixture now covers 31 complete requests
(28 paired-protocol requests plus three correctness trajectories), two generated
tokens each. It verifies exactly one transport construction, closure, fresh
model KV on every request, decode KV growth 2→3, native dispatch restoration,
and all 28 raw records. This uses a deliberately synthetic transport identity
and a small random model solely to test runner control flow; it is **not**
XDMA, pretrained-model, RTL or board evidence. Combined runner/protocol tests
now total 13 passing tests; log: `request-benchmark-protocol/integrated-session-tests.log`.

## 151 software staging checkpoint

Committed runtime `e1516238` is staged independently at
`/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238` on151.
Its transferred archive SHA256 was checked before extraction. Four attention
runner tests pass with the old environment used read-only (Python3.13.17,
Torch2.6.0+cu124). The suite mocks hardware construction; it performs no actual
MMIO/DMA or programming. Evidence: `evidence/board-runtime-151-software`.

Sysfs currently maps xdma0 to0000:18:00.0; this is a point-in-time mapping, not
loaded-image verification. Transformers is absent from the inspected environment,
so a separate pinned model environment remains to be prepared before pretrained
execution. The runtime directory is a source subset for execution, not a full
RTL/source reproduction checkout. Old source/build/test directories were unchanged.

### Isolated pinned dependencies on151

Direct PyPI installation timed out (exit2); its attempt01 directory and log are
preserved. An offline copy of the18 pinned distributions from the validated
local model environment was unpacked into `model-packages-attempt02`, separately
from the old Python environment. All3373 copied file hashes match; the bundle
SHA256 is `1b6ce617fb645a85a9a4f700676bf1c2a0e19f61eb6e4f7b55364942e7f46f45`.
Use the existing Python interpreter read-only with this explicit target:

```bash
export RUNTIME=/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238
export PYTHON=/home/zhangsi/ICT-FSA/ict-fsa-a150-llm-attempt01/source/generators/fsa/python/.venv/bin/python
export PYTHONPATH="$RUNTIME/model-packages-attempt02"
```

Ten pretrained-runner software tests pass in that configuration, including
no-fallback accounting and failure preservation. This copied dependency set was
validated on these x86_64/CPython3.13 hosts; it is not a portable replacement for
installing the pinned dependencies on arbitrary systems. Exact versions, file
hashes and failure/success logs are in `evidence/board-runtime-151-model-env`.
The pinned Qwen snapshot is under `$RUNTIME/model-snapshots/` with its revision
as directory name; all seven files match the committed snapshot lock. No FPGA
execution or programmed-image identity follows from staging these files.

The real pinned Qwen3-0.6B tokenizer/model also load successfully on CPU in
that staged environment (28layers,596049920parameters, Transformers4.51.3,
Torch2.6.0+cu124). `qwen-cpu-load01.json` records zero FPGA calls. This proves
CPU initialization only, not generation or hardware model acceptance.

DeepSeek snapshot staging and CPU initialization also pass on151: five pinned
files,28layers,1777088000parameters, zero device access. The emitted Transformers
sliding-window/eager warning is preserved in `deepseek-cpu-load01.log.gz`; CPU
loading does not establish model generation or FPGA numerical acceptance.

### Actual-model software trajectories on151

The staged runtime also completes both real-model four-token tests, using native
CPU, teacher-forced protocol emulation and independent free protocol emulation.
Every model has112 attention dispatches in each emulated trajectory. Qwen uses
1792 completed teacher tiles and DeepSeek1344; all submitted/completed counts
match and every execution record is explicitly software-protocol-emulation.
The four native/free token IDs match for both models. Maximum same-context logit
absolute differences are0.00891733169555664 (Qwen) and0.01793217658996582 (DeepSeek).
Saved logits were independently checked against the summaries, and runtime
source file hashes match committed `e1516238`.

These concurrent runs establish deployment functionality, not fair CPU timing,
FPGA/PWL behavior, model quality or speedup. Both report zero FPGA calls.
Full logs/data remain under the staged151 runtime and the local evidence paths;
summaries, calls, hashes and scope are archived in
`evidence/board-runtime-151-trajectories`. The remaining immediate prerequisite
for board attention and model validation is manual loading/confirmation of the
new SA01 image and exclusive device/workspace ownership. Do not infer that from
successful software tests or from the staged file hashes.

## Reproduce the retained host optimization separately

The complete six-case decision is in [prepared-gqa-acceptance.md](prepared-gqa-acceptance.md).
Use host source `255c05b1` for this comparison. It does not require rebuilding or
programming the standard-attention image. The physical source/image pins in the
source-to-image guide remain unchanged. Tools added later do not change this
frozen backend source. Baseline host source is `e1516238`.

The commands below reuse **already verified** pinned model/package/image assets
from the established151 runtime; they are not a fresh-machine dependency install.
For a new machine complete the environment/model asset setup earlier in this
page first. Use an absolute path for each variable. Preserve existing results and
choose a new runtime directory. Run this in a subshell so failure handling does
not change the interactive login shell:

```bash
export SOURCE_REPO=/absolute/path/to/local/ICT-FSA
export ASSETS=/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238
export NEW_RUNTIME=/home/zhangsi/ICT-FSA/standard-attention-runtime-255c05b1-reproduce01
# FSA_PYTHON must be the verified model Python environment from this guide.
(
  set -euo pipefail
  test ! -e "$NEW_RUNTIME"
  mkdir "$NEW_RUNTIME"
  git -C "$SOURCE_REPO" archive 255c05b1 \
    examples/standard_attention generators/fsa/python/fsa/xdma_mmio.py \
    | tar -xf - -C "$NEW_RUNTIME"
  for name in model-snapshots model-packages-attempt02 bits-experimental01; do
    test -d "$ASSETS/$name"
    ln -s "$ASSETS/$name" "$NEW_RUNTIME/$name"
  done
  git -C "$SOURCE_REPO" rev-parse 255c05b1 > "$NEW_RUNTIME/source-commit.txt"
)
export PYTHONPATH="$NEW_RUNTIME/model-packages-attempt02"
```

Only when no other process owns the board and the operator-confirmed image/device
mapping remains valid, run the eight-case attention gate using the command earlier
in this guide with `NEW_RUNTIME` as its source and a fresh result directory. After
reviewing its saved outputs, run the same six-case performance matrix:

```bash
"$FSA_PYTHON" -u "$NEW_RUNTIME/examples/standard_attention/run_baseline_matrix.py" \
  --runtime "$NEW_RUNTIME" --out "$NEW_RUNTIME/candidate-matrix01" \
  --device xdma0 --bdf 0000:18:00.0 \
  --bit-sha256 91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43
```

Do not run this command concurrently with the active context suite on151. It
executes real hardware work; a manifest/dry-run does not acquire a device lock or
prove exclusivity. Use the separately documented read-only comparison tool with
both complete matrix manifests. The expected result is measured improvement in
host preparation under matching workloads, not a guaranteed speedup on a new
machine. Per-case logs, saved logits, provenance and counts must be retained.
