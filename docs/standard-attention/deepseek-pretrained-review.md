# DeepSeek-R1-Distill-Qwen-1.5B pinned software path

This is a separate software-emulation target, not accepted FPGA/model support.
The public model is pinned to revision
`ad9f0ae0864d7fbcd1cd905e3c6c5b069cc8b562`. The repository's
`examples/standard_attention/deepseek_snapshot.json` records exact config,
generation-config, tokenizer and weight SHA256 values. The 3554214621-byte
weight is pinned to official LFS SHA256
`58858233513d76b8703e72eed6ce16807b523328188e13329257fb9594462945`.
Small files were checked against the pinned Git blob IDs before creating the lock.

Its pinned config uses Qwen2, 28 layers, hidden size 1536, 12 query heads and two
KV heads (d128, GQA ratio six). `use_sliding_window=false`; the separate
`sliding_window=4096` field does not authorize enabling windowed attention in the
backend. The native checkpoint dtype is bfloat16; this comparison explicitly
loads CPU float32, then applies the existing FP16 QK / FP32 V / flush-subnormal
adapter policy. This is not a bfloat16-native implementation or long-context RoPE
validation. No remotely supplied Python model code is executed.

With the pinned model Python environment (Transformers 4.51.3), download only the
locked files into a separate cache, preserving the returned snapshot directory:

```bash
export HF_HOME=/path/to/separate/model-cache
SNAPSHOT=$(python - <<'PY'
import json
from pathlib import Path
from huggingface_hub import snapshot_download
lock=json.loads(Path('examples/standard_attention/deepseek_snapshot.json').read_text())
print(snapshot_download(repo_id=lock['repo'], revision=lock['revision'],
                        allow_patterns=list(lock['files'])))
PY
)
python examples/standard_attention/run_pretrained_emulation.py \
  --model deepseek-qwen --snapshot "$SNAPSHOT" \
  --out /path/to/new-deepseek-software-attempt --new-tokens 4 --threads 4
```

The runner requires the exact locked file set/hash and model config before
loading. It measures native CPU, teacher-forced emulated attention, and free
emulated generation with explicit zero FPGA calls. Default `--model qwen3`
retains the prior Qwen target; the board runner now also has an explicit `--model deepseek-qwen` selector
under the same hardware/image prerequisites (see the board entry below).
No latency here is a board speedup measurement. Short greedy tokens without a
chat template are a plumbing smoke, not reasoning/model-quality evaluation.

Nine focused snapshot/board-runner tests pass, including missing/corrupt tokenizer,
wrong revision, enabled sliding window, accounting and no-device checks. The complete weight download/hash check and fixed-weight inference have now
completed as described below. Qwen RTL replay and physical builds continue
independently.

## Fixed-weight software smoke measurement

`/tmp/fsa-deepseek-pretrained-attempt01` completes with exit 0 after full official
weight SHA256 verification. Prompt: `The capital of France is`, four greedy
steps, float32 CPU model, four CPU threads, Transformers 4.51.3. Native,
teacher-forced and independently free-generated tokens all equal
`[12095, 11, 279, 6722]` (` Paris, the capital`). Each emulated trajectory has
112 attention dispatches and 1344 completed tiles, all explicitly labeled
`software-protocol-emulation`; FPGA calls are zero. Teacher trajectory flushes
36 Q and 28 K subnormal values under the declared policy.

Same-context maximum absolute logit differences by step are 0.0179322,
0.0121908, 0.0142384 and 0.0113773; all four argmaxes match. These differences
exceed the random-weight adapter fixture's 0.01 test threshold, which was never
a pretrained-model acceptance limit. No tolerance is relaxed or newly invented
to turn this measurement into a model-quality pass. Multiple prompts, longer
contexts, quality criteria, actual RTL arithmetic and board closed-loop inference
remain necessary. Matching four greedy tokens alone does not prove those.

Raw per-call timings are preserved in summary.json; they are single-run software
measurements under concurrent synthesis/simulation load, without warmup/repeats.
They are not a fair CPU/FPGA benchmark or acceleration claim. The complete 60-test
software suite also passes, and the existing locked Qwen snapshot still validates.
Evidence: `evidence/deepseek-pretrained-smoke` (calls/logits compressed, hashes).

## Actual QKV capture and pending RTL check

The pinned model now produces 28 selected-head prefill captures (one per layer)
at `/tmp/fsa-deepseek-real-qkv-attempt01`. Selection uses the largest visible
score range per layer. The maximum is 161.1484375, materially wider than the
previous Qwen example; current arithmetic range support must be measured rather
than assumed. The manifest records exact tensor hashes and GQA head mapping.
Capture evidence: `evidence/deepseek-qkv-capture`. The preceding layers run in
software protocol emulation, not RTL/FPGA.

`prepare_model_capture.py` verifies the pinned model file identities, 28 layers,
12:2 GQA (ratio six), case ordering, absolute causal bounds, tensor byte count and
hashes. The real capture passes; wrong GQA mapping, corrupted hash, wrong revision
and missing cases are rejected before any descriptor output is written.

```bash
python examples/standard_attention/capture_pretrained_qkv.py \
  --model deepseek-qwen --snapshot "$SNAPSHOT" --out /path/to/new-captures
bash prototypes/standard_attention/run_deepseek_captured_attention.sh \
  /path/to/verified-rtl-package /path/to/new-captures
```

Selected-head actual RTL replay is active at
`/tmp/fsa-deepseek-captured-attention.UP1BUm`, using the QK-staged package. It is
not yet accepted. This dedicated runner preserves the existing frozen Qwen runs;
its shared C++ fixture labels cases as “Qwen” (the model family), but the verified
manifest identifies DeepSeek. No closed-loop model or board claim follows from
captured operand replay.

## Selected-head actual RTL result

The 28 selected-head replay completes with exit 0 and post-run source hash checks.
It passes 28 final jobs with max mixed error 1.1282081e-5 and max absolute error
1.77039758e-5 in 427583 simulation cycles. Existing limits are unchanged. The
first-layer 161.1484375 score-range capture also passes: independent FP64 dot /
true-exp / PV reference error is 1.89703808e-12 on 2048 output values, and Python
readback matches the C++ arithmetic oracle exactly for that first capture. This
small error is specific to that input, not a general wide-range error guarantee.
Evidence: `evidence/deepseek-selected-rtl`.

All 12 heads in all 28 layers are now captured for one prefill plus three decode
calls: 1344 cases, with GQA ratio six verified. Full replay is active at
`/tmp/fsa-deepseek-captured-attention.0l73SX`, from
`/tmp/fsa-deepseek-all-heads-decode01`. Its source manifest additionally binds the
model lock file. This full run and closed-loop model/board execution remain
unaccepted; selected-head success does not stand in for them.

## Experimental board entry prepared

[The board runner](pretrained-board-runner.md) now accepts explicit
`--model deepseek-qwen`, with this model's lock and dimensions and unchanged
ownership/image/SA01/no-fallback checks. Default Qwen remains compatible. The full
61-test suite and a real-weight, zero-device dry-run pass. No board execution has
occurred: a physically accepted and operator-programmed standard-attention image
is still required, followed by actual numerical/model/performance validation.
