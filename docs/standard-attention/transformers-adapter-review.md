# Pinned Transformers attention dispatch checkpoint

The adapter targets Transformers **4.51.3** and model types `llama`/`qwen3` only.
It installs a unique attention-interface registry entry for the selected model
and restores the previous dispatch configuration on exit. Projection, RoPE,
Qwen Q/K normalization, model DynamicCache, MLP and sampling remain in the
framework. The SA01 callback receives full post-position-encoding Q/K/V and sends
attention through `grouped_attention`; it does not call a CPU fallback.

Only eval + no_grad/inference_mode, CPU tensors, standard scale 1/sqrt(d), zero
dropout and dense causal append layouts are accepted. The explicit additive mask
must match absolute causal positions exactly. Padding, arbitrary bias, sliding
windows and requested attention weights are rejected. Static-cache/beam/custom
position layouts are not claimed. HF updates KV before dispatch, so a callback
error poisons the adapter and requires discarding that model cache; no rollback
is implied. This path uses HF's cache, not a second BackendKVCache copy.

## Explicit numerical policy

Construction requires `numeric_policy='fp16-qk-fp32-v-flush-subnormals'`.
Post-RoPE Q/K are rounded to FP16 and V to FP32, with subnormals explicitly
flushed to zero and counts recorded per call. Nonfinite values/overflow reject.
The hardware result is cast back to the incoming query dtype before output
projection. This differs from BF16/FP32 native attention and must be evaluated
on real model outputs; the policy is not an assertion of standard exactness.

## Evidence and limits

`check_transformers_adapter.py` builds random-weight two-layer Llama (d64) and
Qwen3 (d128), performs five-token prefill then one-token decode, and compares
logits against the same model with native eager attention. A fixed max absolute
logit tolerance 0.01 was used for plumbing acceptance. Actual maxima:

| Random model | Prefill | Decode | Attention calls | Completed tiles |
|---|---:|---:|---:|---:|
| Llama | 6.91414e-6 | 3.81470e-6 | 4 | 8 |
| Qwen3 | 1.65448e-4 | 1.14262e-4 | 4 | 8 |

The transport is the **software SA01 emulator with true-exp CPU arithmetic**;
FPGA calls are zero. This does not validate PWL hardware error or pretrained
quality. A padded input is rejected before any SA01 submission. Archived logs,
model metadata, environment information and source hashes are in
`evidence/transformers-adapter/`.

## Actual pretrained model preparation

Llama-3.2-1B access returned `GatedRepoError`, HTTP401 in this environment.
It remains a target pending authorized model access; no access control is
bypassed. The other planned target Qwen3-0.6B is accessible and pinned to
`c1899de289a04d12100db370d81485cdf75e47ca`. Its config was downloaded from that
revision; weight download has been started separately and is not yet claimed
complete at this checkpoint. Official source: https://huggingface.co/Qwen/Qwen3-0.6B

## Local test environment

An isolated `/tmp/fsa-standard-model-env` was created with Python3.13.14 and
Transformers4.51.3, leaving the old environment unchanged. It reuses the existing
Torch2.6.0+cu124 installation through an explicitly recorded `.pth` path. This is
local environment reuse, not a standalone portable lock. Archive includes both
new-environment package list and inherited Torch runtime provenance.

```bash
/tmp/fsa-standard-model-env/bin/python examples/standard_attention/check_transformers_adapter.py
```

Next: finish pinned weight acquisition; run native and SA01-emulated pretrained
prefill/logits/generation, measure conversion error, then replace the emulated
transport with the accepted physical image and track real hardware participation.
