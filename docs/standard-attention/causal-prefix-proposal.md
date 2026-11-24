# Prospective causal-prefix scheduling change

Status: software contract experiment only. The running255c05b1 backend and
bitstream are unchanged; no board speedup or RTL equivalence is claimed.

Current `backend.py` packs/submits every Q-block × KV-block pair, then marks the
last block using full KV length. `descriptor.py` and the RTL controller enforce
`last_tile == (key_base +16 >= kv_length)` and stable kv_length within a context.
Simply skipping masked-future descriptors would therefore fail completion or
violate the accepted protocol.

For a causal Q block beginning at local row qi with r valid rows, all query
positions are at most `query_start + qi + r -1`. A candidate may describe only
`effective_kv_length = min(full_kv_length, query_start + qi + r)` for that block,
start a fresh context at key0 and end at that effective length. Causal mask
checks within the final partial block remain necessary. The context's length
must stay constant until its final successful completion. Noncausal execution
must retain full KV length. Empty KV still needs the defined zero-output task.

The standalone `test_causal_prefix_contract.py` passed15 shape/dimension cases:
d16/64/128, prefill tails, nonzero query offsets, query positions beyond available
KV,1024-KV decode and empty KV. Independently computed FP64 full-mask results
match prefix-trimmed block results at1e-12; every constructed descriptor sequence
passes current host protocol validation. This does not exercise RTL PWL softmax,
finite-precision recurrence or real MMIO. Those remain required before adoption.

Predicted task counts for Qwen28 layers ×16 Q heads, four generated tokens:

| Input tokens | Current tiles/trajectory | Prefix candidate tiles/trajectory | Reduction |
|---|---:|---:|---:|
|256|137,536|83,776|39.09%|
|512|503,104|280,896|44.17%|
|1024|1,922,368|1,019,200|46.98%|

These are schedule counts, not speedup predictions. Decode at the end of the KV
cache has no future blocks to omit. The current work still uploads data per head,
so persistent on-device KV and batched descriptors are separate larger changes.

After the frozen full-grid context suite completes, implement this as a distinct
host candidate, preserving full-input validation before I/O and per-invocation
cache lifetime. Compare emulated protocol/results first, then captured RTL
recurrence with full-grid outputs, then serial board attention and actual model
trajectories. Update expected counts deliberately; do not loosen the existing
strict A/B comparator that requires equal traffic for the prepared-GQA change.
Keep baseline results and report the changed workload separately. If removing
all-masked tail tiles changes finite-precision outputs, investigate it before
acceptance rather than assuming mathematical equality proves RTL equality.

## Local opt-in prototype, not deployed

`AttentionBackend(..., causal_prefix=True)` now selects the candidate schedule;
the default isFalse. The current151 runtime remains frozen at255c05b1 and is not
changed. This first prototype still validates and pre-packs all input tiles, then
filters the submission list. It therefore preserves rejection of invalid values
in masked-future inputs; it primarily targets dispatch/DMA/compute count, not
all possible packing savings. Each Q context uses a fixed effective KV length
and a matching final descriptor. Noncausal calls retain the full grid. Grouped
job-ID admission remains conservatively based on the original full-grid count.

All92 standard-attention Python tests pass, including new comparisons over30
single-head schedules (three dimensions, five length/offset cases, both causal
modes), GQA with two batches/shared KV heads, input mutation across calls and
invalid values in omitted future data. Existing fault-poison checks also pass.
The captured log includes the existing Transformers eager sliding-window warning
from software fixtures; no sliding-window support is claimed.
[Software evidence](evidence/causal-prefix-software01).

Required next gates remain actual RTL recurrence equivalence and separate board
attention/model results. Mathematical/software agreement does not certify the
finite-precision all-masked-tail behavior of the hardware. Do not enable this
option in the ongoing frozen context suite or mix its lower traffic counts into
the earlier prepared-GQA A/B comparison.

## Frozen real-RTL schedule comparison

The new `run_causal_prefix_attention.sh` runner executed against the unchanged
`/tmp/fsa-package-pv-bank-swap01` package. It reuses the real AXI control/memory
fixture, sliced arithmetic/PWL/normalization oracle, stalled response handling
and output memory checks. Full-grid and prefix tasks execute consecutively with
fresh contexts and identical query/key/value operands, then compare every final
output word bit-for-bit. No reset is inserted between the paired tasks.

All18 pairs pass (d16/64/128 × six shapes: early full block, one-row tail,
nonzero offset, decode, empty KV, KV shorter than query position). There are36
final tasks,57 full-grid tiles and36 prefix tiles,773408 cycles. Worst independent
true-exp mixed/absolute error is3.72795083e-05. Source/package checksums passed
before and after execution. Verilator5.020 and GCC version are recorded in the
[evidence](evidence/causal-prefix-rtl01). Simulation exit code0.

This is bounded actual RTL evidence, not a general formal equivalence proof and
not real board/model acceptance. The host flag remains opt-in and is not deployed
to the running full-grid context suite. Next requires separate board attention
and model checks after that suite releases the device, with updated expected
counts and a retained full-grid comparison.

```bash
bash prototypes/standard_attention/run_causal_prefix_attention.sh "$VERIFIED_RTL_PACKAGE"
```

Use the same verified bank-swap package or reproduce it from its pinned physical
source. Earlier packages or a host-only source pin do not identify the RTL used.
