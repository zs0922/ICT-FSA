# Pinned pretrained Qwen3 software comparison

This runner uses the actual pretrained Qwen3-0.6B weights at revision
`c1899de289a04d12100db370d81485cdf75e47ca`. It is **software protocol emulation**:
no FPGA access, no hardware performance and no PWL arithmetic acceptance.
It loads the model as FP32 on CPU; the native reference is eager attention.
The adapter explicitly converts post-RoPE Q/K to FP16 and V to FP32 with
subnormal flushing. See `transformers-adapter-review.md` for that policy.

```bash
export HF_HOME=/tmp/fsa-standard-hf
export MODEL_PYTHON=/tmp/fsa-standard-model-env/bin/python
# Fixed revision, no mutable main branch; preserves the shared download cache.
"$MODEL_PYTHON" - <<'PY'
from huggingface_hub import snapshot_download
print(snapshot_download('Qwen/Qwen3-0.6B',
    revision='c1899de289a04d12100db370d81485cdf75e47ca',
    allow_patterns=['*.json','*.safetensors','*.txt','*.jinja'],max_workers=2))
PY
# Use the completed snapshot path printed above. OUT must not already exist.
"$MODEL_PYTHON" examples/standard_attention/run_pretrained_emulation.py \
  --snapshot "$HF_HOME/hub/models--Qwen--Qwen3-0.6B/snapshots/c1899de289a04d12100db370d81485cdf75e47ca" \
  --out /tmp/fsa-qwen3-pretrained-attempt01 --threads 4 --new-tokens 4
```

The code checks target config dimensions, requires completed safetensors whose
SHA256 matches the immutable hub blob identity, hashes downloaded files and records
Torch/Transformers versions, prompt token IDs and policy. It then runs:

1. Native eager prefill and greedy decode, recording logits/times.
2. SA01 emulator prefill/decode, feeding the **native tokens** so every logit
   comparison uses the same input context. It records absolute error and argmax
   agreement, without retroactively choosing an acceptance threshold.
3. An independent SA01 emulator greedy sequence with a fresh framework cache,
   recording actual token IDs/text. Diverging generation is not concealed.

The report requires exactly layers × forward calls to reach the adapter.
`calls.json` includes per-layer sequence positions and backend tile counters.
`logits.pt` saves the compared CPU tensors; `summary.json` records metrics and
labels FPGA calls as zero. An adapter failure terminates the run; there is no
fallback. Stage times include CPU work and software-emulated SA01 overhead and
must never be presented as accelerator throughput or TTFT.

The fixed four-token prompt run is a smoke experiment, not a model-quality
benchmark. Broader prompts, long prefill, PWL/FPGA attention, repeated decoding,
and final performance acceptance remain required. The runbook environment
currently reuses the earlier Torch environment; see the framework checkpoint
for local provenance and the outstanding standalone environment lock.

The first pretrained software run is now complete; measured results follow. Llama-3.2-1B remains pending authorized gated-model
access. Existing results, device state and bitstreams are unchanged.

## First measured pretrained result

Fixed prompt `The capital of France is` encoded to `[785,6722,315,9625,374]`.
Native eager, same-context emulated argmax, and independent emulated greedy all
produced `[12095,13,576,6722]`, decoded as ` Paris. The capital`. This is a
four-token smoke result, not broad generation-quality acceptance.

| Step | Max absolute logits error | Argmax matches | Native model call (ms) | Emulated model call (ms) |
|---|---:|---|---:|---:|
| Prefill5 | 0.00798714 | yes | 111.294 | 238.076 |
| Decode1 | 0.00700855 | yes | 54.055 | 197.370 |
| Decode2 | 0.00702333 | yes | 52.128 | 190.454 |
| Decode3 | 0.00891733 | yes | 51.580 | 191.725 |

Times are single-run CPU full-model calls (4 threads); emulated calls include
Python scheduling and CPU attention. They are not FPGA time or a fair warmed
performance benchmark. 112 attention calls per emulated trajectory (28 layers
×4 forwards); 1,792 completed tiles in the same-context trajectory. Q/K/V
subnormal flush counts over that trajectory were 81/874/0 (full cached K may
be counted again on subsequent calls). FPGA calls remain zero. The difference
from native logits includes the explicit Q/K quantization/FTZ policy; the
emulator uses true-exp, so hardware PWL error remains unmeasured here.

Result directory: `/tmp/fsa-qwen3-pretrained-attempt02`. Evidence including
compressed per-layer calls and logits: `evidence/qwen3-pretrained-smoke/`.
Source hashes, model-file hashes and fixed revision are archived.

The Xet downloader slowed substantially; an independent four-worker HTTP range
download completed in a separate cache and verified final weight SHA256
`f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b`.
Its diagnostic script/log are archived. The original Xet download and its waiting
launcher were explicitly stopped only after the replacement hash passed; old
partial files/logs remain. Completed snapshot used here:
`/tmp/fsa-standard-hf-http/hub/models--Qwen--Qwen3-0.6B/snapshots/c1899de289a04d12100db370d81485cdf75e47ca`.
