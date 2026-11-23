# Online softmax state and exponentiation prototype review

This stage follows the integrated score checkpoint `e0bc77eb`. It processes
natural-domain masked score tiles and produces **unnormalized weights**, a
history-rescaling factor and the updated softmax denominator. It does not produce
attention output or connect to the PE/controller in this checkpoint.

## Recurrence and empty states

Each query lane owns maximum `m`, denominator `l` and an explicit valid bit.
A fresh query block ignores any old state. For the next key tile with valid
maximum `t`, select the maximum over valid old/new candidates:

```
m_new = max(m_old, t)                 # validity selects the operands
alpha = exp(m_old - m_new)            # 0 when there is no old history
p_j   = exp(score_j - m_new)          # 0 for masked keys
l_new = alpha * l_old + sum_j(p_j)
```

If both old history and this tile are empty, `m_new=0`, `l_new=0`, valid=0.
If this tile is empty but history exists, alpha=1 and history is preserved.
Neither case may evaluate infinity minus infinity. A zero maximum is a payload,
not a substitute for a validity bit; otherwise negative valid scores lose to
masked zeros.

The future value numerator must use **the same alpha and weights**:
`u_new = alpha*u_old + sum_j(p_j*V_j)`. Only after all key tiles may normalization
compute `u/l` (empty rows produce zero). Normalizing each tile independently and
then adding outputs would be wrong.

## Arithmetic and numerical policy

The exponent input is the already scaled natural score difference, multiplied
once by FP32 `log2(e)` before EasyFloat EXP2. The initial eight-piece configuration is retained as
an accuracy baseline; the candidate uses 64 pieces without changing production
PE tables or pipeline depth. It must
never be scaled by `1/sqrt(d)` again. The EXP2 fractional approximation is defined
on negative fractions; positive differences are rejected, not extrapolated.

Use current-source EasyFloat for subtraction, log conversion, EXP2 and denominator
FMA. Zero difference returns exactly one. The prototype explicitly flushes
base-two exponents <= -126 to zero; numerical verification must account for this
rather than claim IEEE subnormal support. Nonfinite/unsupported input or
intermediate values must fail explicitly.

For exact coefficients, the eight-piece chord interpolation has a maximum
relative error about 0.000939 on one unit interval. Repeated history rescaling can
accumulate approximation error: `(1+0.000939)^T-1` is a conservative factor-chain
bound, not a measured model error. A one-exponential tolerance must not be
blindly reused for arbitrarily many key tiles. Rounded coefficients and arithmetic
also require numerical checks.

Independent numerical tests compare to true exponential/online recurrence with
an a-priori tolerance reflecting the eight-piece interpolation. A numerical
approximation check is distinct from bit-exact arithmetic proof. The software
reference does not execute on FPGA and is not an implicit fallback.

## Ownership and validation

Buffer all 16 score beats before emitting any result. Validate indices, keep bits
and the supplied maximum/valid descriptor against the actual kept scores. Latch
the descriptor at begin. Updates are tentative until the last output handshake;
old history is committed only then, preventing the next tile from using partially
consumed results. Backpressure must preserve weights, alpha, maximum, denominator
and index. A fault is sticky until reset and must not appear as successful done.

The caller must serialize tiles for the same query/head. There is no multi-query
context address, KV-cache owner or production task descriptor in this prototype.
Fresh marks the beginning of a different query block; this low-level interface
cannot infer that from data. Whole-stream missing input requires a caller watchdog.

## Oracle and acceptance criteria

Two independent tracks are required. The arithmetic oracle derives the selected 8/64-piece
secant coefficients analytically from exp2 endpoints, rounds to FP32, and follows
the documented subtraction, log2 conversion, PWL and denominator rounding order.
It never reads generated RTL constants. In its tested normal domain, weights,
alpha and denominator recurrence must agree bitwise (signed zero maxima compare
numerically). A separate true-exp online reference measures approximation drift.

For the eight-piece baseline, the single-exponential relative error limit is 0.002,
with an absolute bound for FTZ-scale values. Short streams (up to ten tiles) use
a 0.02 true-exp denominator bound. A separate 64-tile stream uses 0.08, above the
conservative 6.19% repeated-interpolation factor bound; this loose mathematical
bound does not replace the strict PWL-state comparison. Actual observed errors
are reported separately. No performance or model-accuracy claim follows.

The 64-piece candidate has preset single-exponential limit 0.00005 and cumulative
denominator limit 0.002 for both short and 64-tile streams. The exact-coefficient
single-factor bound is about 0.000014663; 64 chained factors give about 0.000939.
These limits were chosen before the candidate run, not adjusted to its outputs.
The same frozen runner supplies `FSA_ONLINE_EXP_PIECES` to Scala and the C++
arithmetic oracle. Only 8/64 are accepted, and both choices rerun the same cases.
Increased table/mux size has no physical resource/timing acceptance yet.

## Validation results

Frozen-source root runs both exit 0, with post-run source hashes verified:
8 pieces `/tmp/fsa-online-softmax.vLN7yv`, 64 pieces
`/tmp/fsa-online-softmax.oekNpt`. See
[acceptance manifest](evidence/online-softmax-checkpoint/manifest.json).

Each configuration passes 138 tiles, 35,328 weight comparisons, 2,208 row
recurrences, 12,381 stalled-output checks and 11 rejected transactions. The
64-tile rising-maximum stream accounts for 16,384 weights and 63 nontrivial
history rescalings. Reset during capture and while output is blocked is tested.
Malformed descriptors, mismatched observed maxima/validity, nonfinite/subnormal
input, wrong beat index and normal operands causing intermediate overflow all
reject without output. Signed zero ties are numerically equivalent.

| Observed maximum relative error against true exp | 8 pieces | 64 pieces |
|---|---:|---:|
| Single exponential | 0.000940649 (0.0941%) | 0.000016254 (0.00163%) |
| Online denominator, including 64-tile stream | 0.019307292 (1.9307%) | 0.000139526 (0.01395%) |
| PWL/ordered-recurrence bitwise checks | pass | pass |

The 8-piece error is accumulated approximation bias, not an RTL state mismatch.
64 pieces is selected as the new prototype default based on this controlled
comparison. Both configurations have 20,478 **fixture** cycles, including waits;
this is not an accelerator latency/speed comparison. Larger tables/muxes may cost
area or timing, and no physical comparison has been performed. The eight-piece
mode remains reproducible, and production PE EXP2/pipeline are untouched.

PE/controller integration, PV, division/normalization, standard-model execution,
resource/timing acceptance and board tests remain pending. Neither the 1.93% nor
0.01395% denominator figure is a measured full-attention/model output error.
