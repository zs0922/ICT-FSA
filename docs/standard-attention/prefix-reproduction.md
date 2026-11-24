# Reproduce the opt-in causal-prefix comparison

This uses the already exported, operator-programmed standard-attention
A150/APB100 image. No new bitstream, programming or reset is performed.
The accepted four-workload results are in [the performance report](prefix-performance-acceptance.md).
Do not execute concurrently with any active151 board suite. Wait for its successful
completion and review; an idle process list after a failed task does not establish
hardware quiescence. Device/workspace exclusivity and the loaded image must be
confirmed as in [the board runner guide](pretrained-board-runner.md).

These are local commits, not a claim that they have been pushed. `SOURCE_REPO`
must contain both pins. The model environment and immutable pinned assets must
already be installed according to the board runner guide. This is not a fresh
server dependency bootstrap.

```bash
export SOURCE_REPO=/absolute/path/to/ICT-FSA
export ASSETS=/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238
export PREFIX_RUNTIME="$HOME/ICT-FSA/standard-attention-prefix-reproduce01"
export PREFIX_TOOLS="$HOME/ICT-FSA/standard-attention-prefix-review01"
export FSA_PYTHON=/absolute/path/to/verified/model-environment/bin/python
export DEVICE=xdma0
export BDF=0000:18:00.0
(
  set -euo pipefail
  test -x "$FSA_PYTHON"
  test ! -e "$PREFIX_RUNTIME"
  test ! -e "$PREFIX_TOOLS"
  git -C "$SOURCE_REPO" cat-file -e cb5c4d3f^{commit}
  git -C "$SOURCE_REPO" cat-file -e a4a3a9e9^{commit}
  mkdir "$PREFIX_RUNTIME" "$PREFIX_TOOLS"
  git -C "$SOURCE_REPO" archive cb5c4d3f \
    examples/standard_attention generators/fsa/python/fsa/xdma_mmio.py \
    | tar -xf - -C "$PREFIX_RUNTIME"
  git -C "$SOURCE_REPO" archive a4a3a9e9 examples/standard_attention \
    | tar -xf - -C "$PREFIX_TOOLS"
  for name in model-snapshots model-packages-attempt02 bits-experimental01; do
    test -d "$ASSETS/$name"
    ln -s "$ASSETS/$name" "$PREFIX_RUNTIME/$name"
  done
  git -C "$SOURCE_REPO" rev-parse cb5c4d3f > "$PREFIX_RUNTIME/source-commit.txt"
  git -C "$SOURCE_REPO" rev-parse a4a3a9e9 > "$PREFIX_TOOLS/source-commit.txt"
)
export PYTHONPATH="$PREFIX_RUNTIME/model-packages-attempt02"
export BIT="$PREFIX_RUNTIME/bits-experimental01/STANDARD-ATTENTION-A150-APB100_EXPERIMENTAL.bit"
export BIT_SHA256=91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43
```

Check the file SHA against `BIT_SHA256`; this verifies the file, not the running
FPGA. Preserve the operator's loaded-image confirmation separately. Source and
review tools are deliberately frozen separately; review code does not change the
backend being measured. The shell's `set -euo pipefail` is inside a subshell, so it
does not alter interactive tmux/login behavior.

After the ownership/image prerequisites, the following runs actual hardware.
First compare the eight attention cases in both modes, then Qwen32→4 repeated
model requests. A failure stops this block; do not immediately retry or switch
output directories to bypass it. All output paths must be new.

```bash
export SNAPSHOT="$PREFIX_RUNTIME/model-snapshots/c1899de289a04d12100db370d81485cdf75e47ca"
export PROMPT='The sky is blue. The sun is bright. The sky is blue. The sun is bright. The sky is blue. The sun is bright. The sky'
(
  set -euo pipefail
  test "$(sha256sum "$BIT" | cut -d ' ' -f1)" = "$BIT_SHA256"
  for MODE in full prefix; do
    EXTRA=()
    if [ "$MODE" = prefix ]; then EXTRA=(--causal-prefix); fi
    "$FSA_PYTHON" -u "$PREFIX_RUNTIME/examples/standard_attention/run_board_attention.py" \
      --bitstream "$BIT" --confirm-loaded-bit-sha256 "$BIT_SHA256" \
      --exclusive-device-and-workspace --device "$DEVICE" --bdf "$BDF" \
      --workspace-base 0 --mmio-module "$PREFIX_RUNTIME/generators/fsa/python/fsa/xdma_mmio.py" \
      --out "$PREFIX_RUNTIME/attention-$MODE" "${EXTRA[@]}"
  done
  "$FSA_PYTHON" "$PREFIX_TOOLS/examples/standard_attention/compare_prefix_attention.py" \
    --full "$PREFIX_RUNTIME/attention-full" --prefix "$PREFIX_RUNTIME/attention-prefix"
  for MODE in full prefix; do
    EXTRA=()
    if [ "$MODE" = prefix ]; then EXTRA=(--causal-prefix); fi
    "$FSA_PYTHON" -u "$PREFIX_RUNTIME/examples/standard_attention/run_pretrained_fpga.py" \
      --model qwen3 --snapshot "$SNAPSHOT" --prompt "$PROMPT" --new-tokens 4 --threads 4 \
      --bitstream "$BIT" --confirm-loaded-bit-sha256 "$BIT_SHA256" \
      --exclusive-device-and-workspace --device "$DEVICE" --bdf "$BDF" \
      --workspace-base 0 --mmio-module "$PREFIX_RUNTIME/generators/fsa/python/fsa/xdma_mmio.py" \
      --benchmark-pairs 10 --benchmark-warmups 3 \
      --out "$PREFIX_RUNTIME/qwen32-$MODE" "${EXTRA[@]}"
  done
  "$FSA_PYTHON" "$PREFIX_TOOLS/examples/standard_attention/compare_prefix_benchmark.py" \
    --full "$PREFIX_RUNTIME/qwen32-full" --prefix "$PREFIX_RUNTIME/qwen32-prefix"
)
```

The mode is the only scheduling difference; do not compare runs with different
source hashes, thread counts, model revisions, prompt IDs or images. The saved
prompt length should be32 for this pinned Qwen tokenizer. The checker rechecks
logits, exact sample protocol, CPU/FPGA tokens, per-call task/byte counts and
source identity; it does not establish physical-image authenticity or broad
language quality. It permits a slowdown and reports the observed ratio.

Keep `provenance.json`, `summary.json`, `calls.json`, `logits.pt`, and
`benchmark/samples.jsonl` / `benchmark/summary.json` from both modes. Record the
comparison output and shell exit status as well. Raw cold samples, timing
percentiles and CPU drift must remain available. Do not report polling time as
hardware cycles or bubble. On another server, the original speedup is not a
promised result.

For the exact four-case or long-context matrices, use the archived plans rather
than inventing new input lengths: [repeated matrix](evidence/prefix-benchmark-plan01/plan.json),
[long contexts](evidence/prefix-long-context-plan01/plan.json). Those plans contain
historical absolute paths; create a fresh plan pointing at your runtime/output
paths, preserve prompts/token IDs and pins, and never execute them blindly.
