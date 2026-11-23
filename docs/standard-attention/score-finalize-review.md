# Score finalization review: scale, mask and row maximum

Scope: follow-on to controller-score checkpoint `3a24f9f4`. This review covers
completed FP32 dot scores, scaling, causal/prefix/tail masking and row maxima.
It does not establish EXP2/softmax, PV, standard-model inference, board timing or
hardware support in any existing bitstream. Production RTL is not changed by this
review. Tests and implementation-specific findings are recorded separately below.

## Contract to preserve

The capture interface has 16 query lanes and 16 key beats. For lane `c` and beat
`j`, coordinates are `q = query_base + c`, `k = key_base + j`. These additions
need an extended carry bit; do not wrap UINT32_MAX into an apparently valid index.
Query end is an **absolute exclusive position**, not this invocation's length.
A one-token decode at position 64 therefore uses query base 64 / query end 65.
Keys are absolute zero-origin positions, and `kv_length` is the valid prefix end.

Keep a score only if query is before query end, key is before KV length, and
`!causal || k <= q`. The mask is not an arithmetic multiplier: multiplying a
masked infinity or NaN by zero will not remove it. Explicit keep bits must travel
with score data through output stalls and into exponentiation. Invalid scores
must not participate in maximum, denominator, numerator or numerical-error checks
for active scores; a separate descriptor error may still reject malformed traffic.

Latch all descriptor fields on the transaction handshake and retain them through
last output acceptance. Do not mix a new descriptor with buffered old scores.
Count beats only on accepted input, and hold data/keep/max/last/error stable during
output stalls. There must be exactly one complete descriptor and 16 accepted
beats per tile, or an explicit error/abort response. Reset must flush all validity
and pending arithmetic as well as descriptor ownership.

## Scale domain: two different conventions

`examples/standard_attention/reference.py` uses standard natural-log attention:

```
score = dot(Q, K) * scale
scale = 1 / sqrt(head_dim)   # unless explicitly provided
P = exp(score - max(score)) / sum(exp(score - max(score)))
```

Legacy `Arithmetic.attentionScale` and `generators/easyfloat/fp_consts.py` instead
encode `log2(e) / sqrt(dk)`, because production FSA evaluates EXP2. Current constants
are tied to physical rows in both `FSA.scala` and `Accumulator.scala`. The
`ExecutionPlan.scala` comment saying only `(s-m)*log2e` omits the dimension factor;
read the actual generated constant, not that shorthand comment.

A new natural-domain score-finalize stage must use `1/sqrt(head_dim)`, where d64
and d128 are complete dot dimensions, not physical row count 16 or slice count.
For d16/d64 the scale is exactly 0.25/0.125 in FP32; d128 rounds to FP32. A later
EXP2 stage must multiply the already centered natural-domain score by log2(e)
**once**. Alternatively a consistently documented base-2-domain stage can absorb
log2(e) now, but neither the CPU reference nor online-state formulas may then
silently treat its maximum as a natural-domain value.

The CPU oracle accepts any finite custom scale, including negative or zero.
An RTL prototype limited to positive default scales must reject other values
explicitly rather than silently claim that whole API. If negative scales are
supported, compute max after scaling; scaling an unscaled maximum is incorrect.

## Floating-point acceptance cases

Use a bit-accurate EasyFloat reference for RTL arithmetic and an independent
FP32/numerical reference for attention semantics. They answer different questions.
The existing sliced dot rounds inside the PE and after each FP32 slice addition;
it need not match a hypothetical single fused full-dimension dot bit-for-bit.
Final scaling adds another rounding step. Host double multiplication followed by
float conversion is a useful oracle only for a declared bounded finite-normal
domain; it is not proof of all EasyFloat IEEE special-value behavior.

Required directed tests and explicit policies:

- All-negative row: initialize max with negative infinity plus a separate
  `row_has_value` bit. Starting at zero gives a wrong maximum.
- Empty row / all-masked tile: output row validity false, no exponentiation of
  `-inf - -inf`, and ultimately zero output for a completely empty attention row.
  A single empty KV tile must preserve prior online state rather than reset it.
- Positive/negative zero and ties: choose/document max tie behavior. Numeric
  equality alone is insufficient if test output promises bitwise zero signs.
- Active NaN or infinity: either define supported propagation precisely, or set
  an explicit error and prevent success. Plain unsigned float ordering can select
  NaN as the largest number and conceal a failed result.
- Masked NaN/infinity: verify that invalid entries cannot contaminate valid max
  or trigger a false active-arithmetic failure.
- Overflow: finite input/scale is not enough to ensure finite output. An active
  multiplication yielding infinity must be diagnosed if infinity is unsupported.
- Subnormals/underflow: EasyFloat explicitly flushes subnormal inputs to zero
  (`RawFloat.fromIEEE` marks exponent zero as zero) and underflowed outputs to
  zero (`Rounding.round`). This differs from a default host IEEE float multiply.
  Test smallest normal, subnormal boundary and signed zero using an FTZ-aware
  reference. Existing normal-value score tests do not certify these cases.
- FP32 rounding: include near-half-ULP products, cancellation-produced tiny scores,
  FP16-precision-loss sentinels, d128's inexact scale, and negative values.

## Online softmax handoff

A per-tile row maximum is not the complete row maximum across all KV tiles.
Future state per valid query is `(m, l, O)` and a validity bit. For a nonempty new
tile in natural-domain scores:

```
m_new = max(m_old, tile_max)
alpha = exp(m_old - m_new)   # zero when no prior valid state
p_j = keep_j ? exp(score_j - m_new) : 0
l_new = alpha * l_old + sum(p_j)
O_new = alpha * O_old + sum(p_j * V_j)
```

When both old state and tile are empty, skip exponentials entirely. When only the
tile is empty, preserve old state. P must be reused consistently over all d64/d128
V-output slices; denominator/max/alpha must update once per KV tile, not once per
V slice. Normalize only after every valid KV tile and every V slice has completed.
Row validity must remain independent of the sentinel maximum throughout.

## Integration review boundary

At this checkpoint a standalone finalize test cannot prove controller-to-finalize
wiring, full input scheduling, numerical stability over many KV tiles, or original
attention command compatibility. Preserve existing production execution behavior;
introduce new descriptor/retirement behavior only with separate integration tests.
Actual implementation/test evidence and restricted numerical support must accompany
any claimed pass. No new bitstream or timing acceptance follows from this document.

## Concrete prototype review

Reviewed `score_finalize.sv` and `test_score_finalize.cpp` as introduced in this
checkpoint (final acceptance counts belong to the runner evidence):

- The scale is explicitly natural-domain, fixed to d16/d64/d128; there is no custom
  scale port. Latched descriptor controls mask/arithmetic while the test mutates
  live descriptor pins. Max compares scaled finite numbers with reversed magnitude
  ordering for negatives and explicit zero equality.
- The chosen numerical policy is **strict rejection of every input lane**, including
  masked lanes. This is more restrictive than mask-excludes-nonfinite semantics:
  padded input must still contain safe finite values. Tests intentionally place
  invalid values in an all-masked tile and expect FAULT. A future adapter must
  sanitize padding or preserve this rejection contract; it must not advertise
  arbitrary garbage in masked entries as accepted. This is explicit rejection,
  not silent corruption or fallback.
- Subnormals and a conservative tiny-normal range are rejected instead of being
  silently flushed. Default scale is less than one, so valid finite inputs cannot
  overflow from this multiplication; the output nonfinite check remains useful.
  This rejection does not prove correct gradual-underflow arithmetic.
- Empty rows carry `max_valid=0` and zero max payload. The payload is not a maximum
  over an empty set and must never bypass that valid bit in future online softmax.
- Malformed index/descriptor/numeric input enters a reset-required FAULT state;
  no partial result is emitted. Since the current stage has no timeout, missing
  input beats must be handled by the eventual supervisor rather than silently
  inferred as an end of tile.
- Still needed before full numerical-range claims: legal maximal coordinate
  boundary, minimum accepted exponent, largest finite positive/negative values,
  and both zero signs. Normal bounded randomized tests are useful but do not
  substitute for these directed cases.
