# Model adapter: CPU semantic cache contract

This is the historical CPU-cache reference stage. For the actual model-owned
Transformers cache and FPGA dispatch path, see [Transformers adapter](transformers-adapter-review.md),
[board runner](pretrained-board-runner.md) and [current acceptance](acceptance-audit-current.md).
The CPU reference below remains a reference, not a fallback.

This stage adds `examples/standard_attention/kv_cache.py`. It is a **CPU-only semantic reference**, not an FPGA backend, model inference benchmark, or automatic fallback. `execution_backend` explicitly reports `cpu-semantic-reference`, and `fpga_calls` is zero. No model weights were downloaded and no board was accessed.

## Interface and ownership

`ReferenceKVCache` is configured with layer count, batch size, Q/KV head counts, head dimension, sequence capacity and dtype. Each layer owns independent dense CPU K/V tensors with layout `[batch, kv_heads, sequence, head_dim]`. GQA maps contiguous groups of Q heads to one KV head, as in the existing semantic reference. Caller tensors and inspection snapshots cannot mutate stored state.

`append_and_attend(layer, q, k, v, query_start=..., scale=None)` accepts only new contiguous positions. Q/K are already projected, normalized and position-encoded by the model. `query_start` is an absolute position and must equal that layer's current cached length. New Q/K/V sequence lengths must match; a multi-token call is prefill/chunked prefill and a one-token call is decode. Attention sees cached history plus the appended chunk and applies causal masking using absolute query positions. Default scale is `1/sqrt(head_dim)`; explicit finite scales are accepted.

Validation and reference computation finish before committing new state. Invalid position, shape, dtype, non-finite input or capacity overflow leaves the previous cache unchanged. `clear(layer)` releases a single layer, and `clear()` releases all layers for a new request. There is no implicit eviction or wraparound.

The current contract is intentionally narrow: uniform lengths and positions across a batch, one request per cache object, no padding/variable batch lengths, no sliding window, beam reordering, rollback, thread safety or model-level multi-layer transaction. Failure halfway through a full model forward requires the caller to discard/reset that request's cache; this API does not roll back already committed earlier layers. Return values are FP32 semantic-reference results, not production FSA arithmetic.

## Validation

Run from repository root (with PyTorch available):

```bash
python -m unittest discover -s examples/standard_attention -p test_kv_cache.py -v
```

All **7 tests pass**. Parameterized numerical validation covers 12 combinations: d64/d128, MHA/GQA/MQA and prefill plus eight sequential decode steps or chunked prefill/decode. Concatenated outputs match full-sequence causal reference with atol=2e-6, rtol=2e-5. Additional tests cover layer isolation, clear/reuse, no tensor aliasing, exact capacity, invalid append atomicity and invalid configuration. An injected reference-computation exception leaves the cache unchanged and a subsequent retry succeeds. FP16/BF16 configured caches are separately tested through prefill and decode, preserving stored dtype and producing FP32 outputs matching the reference. This validates cache/position semantics against the existing reference; it does not constitute independent FPGA verification. The reference's separate PyTorch SDPA tests remain necessary.

## Boundary for a future FSA implementation

Keep the same explicit layer, position, lengths and GQA mapping, but replace CPU tensor storage with owned HBM allocation and replace the reference calculation with explicit hardware submission. A hardware implementation must independently prove:

- d64/d128 partial dot-product accumulation, correct scale and causal mask before softmax;
- cache append DMA completion and visibility before attention starts;
- no alias between cache, tensors, instruction memory and scratch allocations;
- one-token/tail handling without padded values entering softmax;
- failure recovery without claiming a partially written cache is valid;
- diagnostics recording loaded design identity, actual FPGA call count, fallback count (zero by default), append transfer time and attention execution time.

CPU allocation/cloning and recomputation here are chosen for clarity, not performance. They must not be used as evidence of board-side KV residency or efficient decode. The existing IFETCH bitstream does not yet provide the required verified standard causal attention path, so this contract cannot currently be substituted into a real model as an FPGA backend.
