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

At this preparation checkpoint weights are still downloading, so no pretrained
results are claimed yet. Llama-3.2-1B remains pending authorized gated-model
access. Existing results, device state and bitstreams are unchanged.
