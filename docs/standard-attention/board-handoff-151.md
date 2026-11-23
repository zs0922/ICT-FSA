# Current standard-attention experiment on151

This is the SA01 standard causal-attention image, not the old d16 IFETCH image.
No device has been programmed by this workflow. Timing/route/DRC and all14
bus-skew constraints pass; production reset/retrain assumptions remain documented
in [the CDC review](bank-swap-cdc-review.md). The current bank-swap DeepSeek1344 and Qwen1792
captured-case replays both pass, with source hashes independently checked. These are RTL operand replays, not a closed-loop FPGA model run.

## Staged artifacts

On `zhangsi@10.128.157.151:2222`:

```bash
export RUNTIME=/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238
export SRC="$RUNTIME"
export PYTHON=/home/zhangsi/ICT-FSA/ict-fsa-a150-llm-attempt01/source/generators/fsa/python/.venv/bin/python
export PYTHONPATH="$RUNTIME/model-packages-attempt02"
export BIT="$RUNTIME/bits-experimental01/STANDARD-ATTENTION-A150-APB100_EXPERIMENTAL.bit"
export BIT_SHA256=91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43
(cd "$RUNTIME/bits-experimental01" && sha256sum -c SHA256SUMS)
```

The84,989,293-byte image and companion hashes were verified after transfer.
Runtime source is committed `e1516238`; hardware package is
`f91a08048b77b3cb80e990ae33dea1c6dc8cbb936591f8a363c4fb45f30b2e49`.
The original source/build/results and Python environment were left intact.
`PYTHONPATH` selects a separate hash-checked dependency directory. It is validated
on these CPython3.13/x86_64 hosts, not promised portable to arbitrary hosts.

The operator must manually program the image above and confirm successful
programming and exclusive use of the device and workspace `[0,24576)` before
running commands that access hardware. File SHA256 and the SA01 capability are
not authentication of the exact currently loaded image. The last read-only
sysfs inventory showed xdma0 at0000:18:00.0; recheck after programming/enumeration:

```bash
export DEVICE=xdma0
export BDF=0000:18:00.0
readlink -f "/sys/class/xdma/${DEVICE}_user/device"
readlink -f "/sys/class/xdma/${DEVICE}_h2c_0/device"
readlink -f "/sys/class/xdma/${DEVICE}_c2h_0/device"
```

This document does not automatically program or reset the board.

## 1. Attention first, after manual loading/ownership confirmation

```bash
"$PYTHON" "$SRC/examples/standard_attention/run_board_attention.py" \
  --bitstream "$BIT" --confirm-loaded-bit-sha256 "$BIT_SHA256" \
  --exclusive-device-and-workspace --device "$DEVICE" --bdf "$BDF" \
  --mmio-module "$SRC/generators/fsa/python/fsa/xdma_mmio.py" \
  --workspace-base 0 --out "$RUNTIME/board-attention-attempt01"
```

If device permissions require root, replace the first `"$PYTHON"` with
`sudo env PYTHONPATH="$PYTHONPATH" "$PYTHON"`; shell expansion passes paths as
arguments without blanket environment preservation. Adding `--dry-run` and
using a different output directory performs file/reference checks only.

Require exit0, `summary.json` status `attention_smoke_pass`, all8 case metrics
within the predetermined mixed-error threshold, and exact matching tile counts.
Keep the full output directory. A failure must stop subsequent board work:
closing handles is not DMA cancellation; do not retry/reset/reuse the workspace
until quiescence is established.

## 2. Qwen teacher-forced and free generation

The Qwen snapshot's seven files match the committed lock and the real model has
loaded on CPU here. After step1 passes, run:

```bash
export SNAPSHOT="$RUNTIME/model-snapshots/c1899de289a04d12100db370d81485cdf75e47ca"
"$PYTHON" "$SRC/examples/standard_attention/run_pretrained_fpga.py" \
  --model qwen3 --snapshot "$SNAPSHOT" --out "$RUNTIME/board-qwen-attempt01" \
  --bitstream "$BIT" --confirm-loaded-bit-sha256 "$BIT_SHA256" \
  --exclusive-device-and-workspace --device "$DEVICE" --bdf "$BDF" \
  --mmio-module "$SRC/generators/fsa/python/fsa/xdma_mmio.py" \
  --workspace-base 0 --new-tokens 4 --threads 4
```

Require both trajectories to record112 attention dispatches, completed jobs and
XDMA execution traces. Compare saved same-context logits, token IDs and free
outputs; completion alone is not model quality acceptance. CPU reference is
explicit and separate; failing FPGA attention never silently falls back.

The staged DeepSeek snapshot has also passed its five file hashes and CPU
initialization on151. For its board run, substitute `--model deepseek-qwen`, snapshot revision
`ad9f0ae0864d7fbcd1cd905e3c6c5b069cc8b562`, and a fresh output directory. Staging
or CPU loading is not hardware model acceptance. Llama access remains outstanding.

## 3. Performance only after numerical acceptance

Repeat the model command with a fresh result path and
`--benchmark-pairs 10 --benchmark-warmups 3`. Preserve paired raw measurements,
TTFT, inter-token latencies, request wall time, tokens/s, per-head preparation,
DMA/control/polling/readback times and call counts. Do not label host polling time
as hardware execution time: the runner reports that measurement as null.
The warmed CPU/FPGA comparison is required before any speedup claim.

Full source-to-bitstream reproduction is described separately in
[source-reproduction.md](source-reproduction.md); this staged directory is a
runtime subset, not a full hardware build checkout.

## Executed handoff

The operator has now programmed the candidate and confirmed exclusive xdma0/18:00.0 use. Attention and both model smoke runs completed; see [actual results](board-results-151.md). Preserve the attempt01 directories; use fresh names for future runs.
