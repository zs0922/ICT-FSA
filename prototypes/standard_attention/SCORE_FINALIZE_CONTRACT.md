# Score finalization prototype contract

`score_finalize.sv` is a standalone, buffered preprocessing stage for softmax. It does not implement exponentiation, normalization, PV, an online max/sum update across key tiles, or a complete attention instruction.

The input contains one 16-query × 16-key score tile. Each 512-bit input beat contains sixteen FP32 query lanes, lane `i` in bits `[32*i +: 32]`. Beat `j` is key `key_base + j`. It is the **final dot product across all head-dimension slices**, not an individual 16-feature partial sum.

On `begin_valid && begin_ready`, the module latches all descriptor fields. Supported `head_dim` values and correctly rounded FP32 scale constants are:

| Head dimension | Scale | FP32 bits |
|---|---|---|
| 16 | 1/4 | `3e800000` |
| 64 | 1/8 | `3e000000` |
| 128 | 1/sqrt(128) | `3db504f3` |

Sixteen real EasyFloat FP32 FMA instances calculate `FMA(score, scale, +0)`. This is the **natural-softmax score**. A later EXP2 implementation must explicitly account for `log2(e)`; this module does not use the legacy combined `log2(e)/sqrt(d)` constant. The generated FMA is compiled from current EasyFloat source. It is combinational; this prototype makes no 150 MHz timing claim and changes no existing PE pipeline.

A lane is kept exactly when `query_base + lane < query_end`, `key_base + beat < kv_length`, and (if causal) `key_base + beat <= query_base + lane`. `query_end` is an absolute exclusive query position; for a one-token decode at position 64, use `query_base=64, query_end=65`. Masked scores become zero and never update maxima. Each row maximum is accompanied by `max_valid`; a completely masked row has `max_valid=0` and `max_bits=0`, not negative infinity. Downstream consumers must use `out_keep` and `max_valid` rather than treating zero as a valid score.

The module accepts sixteen input beats, in index order 0 through 15, with ordinary ready/valid handshakes. It buffers the complete tile before asserting `out_valid`, so every emitted beat has the same final per-query maxima. `max_bits` contains sixteen FP32 maxima in query-lane order. `max_valid` and maxima are final only during output. All output fields remain stable under output backpressure. The last output handshake produces a one-cycle `tile_done` pulse. A new descriptor may be accepted in the following cycle, without reset. Descriptor input changes during capture or output have no effect.

Reset cancels the current transaction, clears maxima/valid and sticky error, and releases the module to IDLE. Buffered data need not be cleared: no output can become valid until all sixteen entries of the next tile are overwritten.

## Explicitly rejected inputs

The following set `protocol_error` and enter a terminal fault state until reset; no output is emitted from a faulted tile:

- Unsupported head dimension.
- `query_base > query_end`.
- Either base greater than `0xfffffff0`, because adding all sixteen lane/beat offsets would overflow uint32. This applies even to masked positions.
- An accepted input beat with the wrong index.
- NaN, infinity or subnormal input in **any** lane, including masked lanes.
- Nonzero inputs whose biased exponent is ≤2 for d16, ≤3 for d64, or ≤4 for d128. This deliberately conservative guard excludes the small normal range that might underflow after scaling; it avoids silently relying on EasyFloat's flush-to-zero behavior. Some otherwise representable boundary values are therefore rejected.
- Nonfinite or subnormal FMA output.

Normal signed values and either signed zero are supported within this bounded range. Floating-point maxima compare signs/magnitudes correctly and treat +0 and -0 as equal. The contract does not promise full IEEE special-value or denormal handling. Supporting those values is future work, not a hidden software fallback.

## Reproduce and acceptance

```bash
bash prototypes/standard_attention/run_score_finalize.sh
```

The runner uses current EasyFloat sources and records class origin, source/tool
hashes, generated RTL and test logs in a fresh `/tmp/fsa-score-finalize.*` directory.
`FSA_TOOL_JAR`, `FSA_MAVEN_CACHE`, and `CHISEL_FIRTOOL_PATH` override the same
bootstrap dependencies described in [real-adder setup](REAL_ADDER.md). Verilator
assertions are enabled, host fast-math is disabled, and source hashes are checked
again after simulation. No board access occurs.

Independent integrator run `/tmp/fsa-score-finalize.Mno7H7` exited 0: 92 complete
tiles, 23,552 output words (including masked zeros), 94,048 maximum-word checks
including stalled cycles, and 15 rejected transactions. Source checks passed.
The tests use real generated EasyFloat arithmetic and an independent host FMA
reference in the explicitly supported normal/zero domain. They cover d16/d64/d128,
causal and noncausal tiles, query/key tails, absolute decode positions, entirely
masked rows, descriptor mutation after acceptance, repeated tasks, backpressure,
mid-capture and stalled-output reset, plus numeric/position boundary cases.
Invalid final input beats are rejected before any output from that tile.

This is a standalone unit: inputs are test score tensors, not wired to the earlier
controller/dot chain yet. No custom scale is exposed, unlike the wider CPU oracle
API. These are per-tile maxima, not persistent online maxima across KV tiles.
In particular, an empty tile must preserve prior nonempty online state; only a
query with no valid key across the complete sequence has zero attention output.

[Accepted evidence](../../docs/standard-attention/evidence/score-finalize-checkpoint/manifest.json)
also records the superseded diagnostic run that failed its source provenance
check. That diagnostic run is not used as acceptance evidence.
