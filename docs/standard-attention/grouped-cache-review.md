# Grouped-head scheduler and backend KV cache

`AttentionBackend.grouped_attention` accepts BHLD tensors with grouped query
heads mapped contiguously to KV heads. Batch and head dispatch hold the same
single-owner lock as the underlying tile scheduler. All tensor values, dtypes,
shapes and the total job-ID budget are checked before the first head is sent.
No expanded K/V head tensor or implicit dtype conversion is required.

`BackendKVCache` stores K/V per layer in host memory. It accepts only contiguous
append at the committed absolute sequence position and commits a new layer cache
only after every head completed successfully. A failure after some heads ran
leaves old CPU cache contents intact but poisons the cache session: this is NOT
hardware rollback. Repeating the call is forbidden until coordinated recovery.
Input K/V are copied, so caller mutation cannot alter stored history.

Supported here: common batch length, causal prefill, chunked prefill and decode;
explicit CPU FP16 Q/K and FP32 V; d16/d64/d128. Projection, RoPE and any Q/K model
normalization must already be applied by the caller. No beam reordering, sliding
window, eviction, arbitrary masks, custom scale, dropout, training or implicit
fallback. Cache does not expose a reset method that could disguise live DMA.
KV is re-uploaded by the serial scheduler; this is not a persistent device cache
or a performance optimization.

## Accepted software evidence

Five new tests pass, with all 44 standard-attention Python tests passing:

- GQA shapes 32/8/d64, 16/8/d128, 12/2/d128 with 17-token tail prefill.
- Two layers, batch2, 4/2/d64: prefill17 then decode1 then append2, each compared
  against masked Torch SDPA on identical quantized inputs.
- Invalid data in a late batch/head produces zero uploads.
- A failure after a subset of heads completed preserves old cache and poisons
  both backend and cache; retry is rejected.
- Capacity and append-position errors produce zero uploads.

These use `EmulatedTransport` from the test suite and true-exp CPU computation.
They establish scheduling/layout/cache semantics, not PWL hardware numerics,
FPGA participation, pretrained-model output quality or physical acceptance.
Logs and source hashes: `evidence/grouped-cache/`.

```bash
"$FSA_CONST_PYTHON" examples/standard_attention/test_backend_cache.py
"$FSA_CONST_PYTHON" -m unittest discover -s examples/standard_attention -p 'test_*.py'
```

Next physical work uses the separately generated standard configuration and new
output directories. The historical A150 image is incompatible with SA01. Model
weights/revisions and framework adapter are still required before model claims.
