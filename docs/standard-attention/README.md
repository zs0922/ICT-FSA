# Standard causal-model attention: first implementation checkpoint

Branch: `codex/a150-standard-attention`. Base: `a9f17468` (A150 IFETCH work).
No existing bitstream, PE pipeline, source checkout, or board results are modified.
No model weights downloaded and no FPGA calls performed in this checkpoint.

## Target and honest support boundary

First target: Llama-3.2-1B attention semantics, batch 1, head dimension 64,
32 query heads / 8 KV heads. Qwen3-0.6B and DeepSeek-R1-Distill-Qwen-1.5B
need dimension 128. Actual downloaded model revision/config must be pinned
before model integration; these names are not evidence of model execution.

Projection, model-specific Q/K processing, RoPE, MLP, output projection,
LM head and sampling remain in the host framework. FSA will receive Q/K
AFTER the model's position transform. Reference inputs use BHLD layout.

## Source audit: cannot enable this by changing Python checks

* `generators/fsa/python/main.py:scaled_dot_product_attention` asserts `bc == d`.
* `generators/fsa/python/fsa/kernel.py:mx_load_stationary` requires the stationary
  tile's last dimension equal the physical array row count.
* `generators/fsa/src/main/scala/fsa/ExecutionPlan.scala` ATTN_SCORE schedule
  performs score MAC, comparator maximum update, subtraction and EXP2 in one
  scheduled sequence. Existing score accumulation flag concerns online
  softmax state across KV blocks, not arbitrary dimension-slice QK accumulation.
* `generators/fsa/src/main/scala/fsa/FSA.scala` builds AttentionScale with
  `attentionScale(SA_ROWS)`; `Accumulator.scala` also uses `attentionScale(rows)`.
  Changing just the host scale argument leaves these hardware constants wrong.
* Existing Python backend rejects causal/mask and dimension != 16 deliberately.

Therefore, eight independent d16 attention calls cannot implement d128
attention. The full dot product must be accumulated BEFORE maximum/softmax.
Likewise, masking output after softmax is incorrect.

## Implemented CPU semantic oracle

`examples/standard_attention/reference.py` explicitly runs on CPU and is NOT a
backend fallback. Supports GQA grouping, finite floating inputs, absolute query
positions, prefix KV valid lengths, d16/d64/d128 and nonmultiple sequence lengths.
All-masked rows explicitly return zeros. Its FP32 arithmetic is a semantic
oracle, not a bit-accurate replacement for PyEasyFloat.

`require_current_fpga_support` is an explicit refusal gate for the unimplemented
standard multihead adapter. It must never be represented as hardware support.

Run with an existing Python environment containing PyTorch (no Vivado needed):

```bash
python examples/standard_attention/test_reference.py
```

Validated with Python environment from the earlier LLM backend, Torch 2.6.0+cu124,
CPU only: five unittest methods pass, including 27 shape/GQA/position combinations
against PyTorch SDPA using an EXPLICIT position mask. Also tests future-token
invariance, padded/empty keys, decode accessing full history and FPGA rejection.
No timing or hardware correctness claim follows from these software tests.

## Next hardware design and acceptance gates

1. Define score accumulation storage and instructions: clear/start, accumulate
   dimension slices, finalize score. Retain score tile until all d/16 slices
   complete; update row maximum only after completion. Audit accumulator port
   conflicts and scratchpad capacity before choosing PE vs accRAM storage.
2. Provide dimension-dependent scaling in BOTH score and online rescale paths;
   keep existing d16 mode and its regression behavior intact.
3. Add score validity by absolute Q/K positions before max/EXP2. Entire future
   tiles may be skipped; diagonal/tail elements must be excluded individually.
   Explicitly handle empty rows without -inf minus -inf causing NaNs.
4. Validate d64 then d128 with RTL simulation, PyEasyFloat arithmetic reference
   extensions and SDPA semantic checks. Test odd lengths, chunked prefill,
   Qlen=1 decode, repeated tasks and mask boundaries before full implementation.
5. Add multihead dispatch/GQA mapping and persistent per-layer KV allocations;
   upload full KV first only as an explicitly slow correctness mode. Next add
   append-only resident KV and batched descriptors.
6. Pin model + framework revision; compare one layer, prefill logits, then
   generation. Record actual FPGA calls, fallbacks=0, transfer bytes, API time,
   hardware time, TTFT and decode latency. Keep CPU-reference timing separate.

No automatic board programming. A new image requires full regression and routed
implementation; do not reuse the old IFETCH timing/bitstream as new RTL evidence.

## Second checkpoint

See [datapath proposal and standalone tests](datapath.md). Added tiled online
attention specification and a separately simulated position-mask RTL prototype.
These validate building blocks; no production RTL path or real model is enabled.
