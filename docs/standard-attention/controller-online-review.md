# Controller-to-online-softmax integration review

This checkpoint extends `f0c256aa`: connect real controller/SRAM/PE scores,
ordered FP32 dimension-slice accumulation, natural score scale/mask/tile maximum,
and the online exponent/denominator stage. No injected score stream substitutes
for the PE in the integrated test.

## Two distinct completion boundaries

The finalizer knows its complete tile maximum only after buffering all raw scores.
The online stage must begin from that completed descriptor, not from a live maximum
while dots are still accumulating. Its input must then handshake every finalized
score/keep beat exactly once. Fresh/query metadata must belong to the original
outer begin even if the caller changes the live input pins meanwhile.

Finalizer `tile_done` means its score tile has been transferred downstream. It
does not mean the outer job can release SRAM, accept another query or report done.
Only consumption of the final online weight beat retires the outer tile. Errors
in either stage close all work admission; reset and mesh drain are required.

## Online context ownership

The first tile of a context must use fresh. A continuation must preserve query
base/end, head dimension, causal mode and KV prefix length, and use the next
16-key base. This prevents accidental mixing of unrelated histories or repeated/
skipped key tiles. Descriptor mutation during a task must not change the checks
or arithmetic. The low-level context still has no model/layer/head ID; software
must use fresh when those identities change, even with identical dimensions.

Starting fresh at a nonzero key base intentionally defines a new history over
that suffix; it does not magically include preceding KV tiles. Full causal
attention requires the caller to schedule its entire intended key prefix.

## Verification boundary

Retain independent command-anchored SRAM address/data and PE wavefront checks,
raw/aligned FP32 score checks and scaled/masked score handshakes. Compute the
online expectation from independently generated Q/K values with the documented
rounding order, not from DUT-observed weights. Check PWL arithmetic and state
recurrence bitwise, and report true-exp approximation error separately.

Exercise d16/d64/d128, multiple key tiles, empty causal future tiles, padding,
decode positions, fresh context reuse, random/forced output stalls, malformed
contexts and descriptors. A 64-key-tile fixture is useful coverage but is not a
complete seq1024 attention or model workload without PV and normalization.

## Next PV boundary

PV needs the **same** alpha and unnormalized weights as the denominator. Buffer
weights for 16 query lanes × 16 keys. For each value slice (16,64,128 dimensions
mean 1,4,8 slices), each query/value numerator element follows:

```
num = round(old_num * alpha)           # once per tile per element
for key in 0..15:
    num = fma(weight[key], V[key], num)
```

Reapplying alpha per key, or applying it again when revisiting a value slice,
would incorrectly shrink history. Keep numerator state FP32; feeding FP32 weights
through the legacy FP16 PE interface needs an explicit accuracy decision, not a
silent cast. The future wrapper must not acknowledge a complete tile until all
value slices are incorporated. If online denominator commits before PV consumes
all weights, buffer/ownership and fault-abort rules must ensure both histories
cannot resume inconsistently. After the final key tile only, divide each row by
its denominator, with zero output for an invalid/empty row.

This defines the next implementation contract; PV hardware and division are not
implemented in this checkpoint. No model, physical timing/resource acceptance or
new bitstream is implied.

## Results

Frozen-source integrator run `/tmp/fsa-controller-online.0P6CaG` exits 0;
post-run source verification passes. The test is compiled with Verilator assertions
and current-source class-origin checks. See
[acceptance manifest](evidence/controller-online-checkpoint/manifest.json).

| Check | Count |
|---|---:|
| Completed tiles / history continuations | 114 / 78 |
| Dimension slices / controller commands | 267 / 534 |
| Full-row SRAM writes / reads | 8,544 / 8,544 |
| SRAM data / PE wavefront comparisons | 136,704 / 136,704 |
| Raw / aligned FP32 score comparisons | 68,352 / 68,352 |
| Scaled score / output weight comparisons | 29,184 / 29,184 |
| Actual FP32 inter-slice additions | 39,168 |
| Online state word comparisons including stalls | 80,512 |
| Descriptor poisoning / completion pulses | 114 / 114 |
| Invalid descriptor/context rejection cases | 12 |

The longest stream has 64 consecutive key tiles with fixed Q and changing K.
Other streams cover d64/d128 and causal decode/empty future tiles. Tests retain
exact PWL/rounding-order agreement. For these fixtures the maximum exponential
relative error against true exp is `1.47956669e-5` (~0.00148%); maximum denominator
relative error is `1.84637737e-5` (~0.00185%). These fixtures differ from the prior
adversarial rising-max online test, so the smaller error is not a new arithmetic
optimization or a replacement for that earlier error measurement.

The 56,729 fixture cycles include writes, imposed stalls, rejection checks and
reset drain. They are not a seq1024 inference time. No runtime reset mid-task,
integrated numeric fault injection, DMA or production frontend is exercised here.
The standalone final online stage was also rerun with the macro change: 138 tiles,
35,328 weights and 11 rejections pass, with post-run source hashes verified
(`/tmp/fsa-online-softmax.yXgRez`). Its standalone coverage is not attributed to
the full controller chain.

Review caught two test/harness issues before final acceptance: varying Q along
with K did not represent one query context, so the stream now fixes Q and
recomputes all independent dot expectations; the integrated oracle is explicitly
64-piece, so the runner now rejects an 8-piece request before building. The
standalone runner remains the supported accuracy comparison entry.

PE depth and production defaults are unchanged. PV and normalization remain the
next required implementation; there is no new bitstream or model result.
