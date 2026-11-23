# FP32 numerator and normalization acceptance

Baseline: `5ea00c4e`. Two standalone RTL prototypes were independently rebuilt
and tested by the integrator from frozen current sources. No existing source
checkout, build result, bitstream or board state was replaced.

| Root acceptance | PV numerator | Final normalization |
|---|---:|---:|
| Run directory | `/tmp/fsa-pv-accumulate.Qivvjw` | `/tmp/fsa-normalize.J8InGt` |
| Transactions | 97 key tiles | 120 jobs |
| Output FP32 words | 41,984 | 133,120 |
| Rejected cases | 26 | 14 |
| Fixture cycles (not performance) | 57,195 | 49,537 |
| Numerical check | Bitwise independent `std::fma` recurrence | NR oracle plus CPU division tolerance |

Both runners exited zero and all source hashes passed. PV covers dimensions
16/64/128, a continuous 64-key-tile history, alpha zero/one/fractions, negative V,
cancellation, FP32 rounding order, fresh history, newly valid rows, nonzero masked
weights, descriptor mutation and 3,517 backpressure checks. Tests also reset during
capture, computation and blocked output. Overflow and nonzero underflow fail closed.

Normalization covers dimensions 16/64/128, denominator 1, 2, immediately below 2,
large counts and deterministic random denominators, empty rows, signed numerators,
backpressure, descriptor mutation, reset and invalid numbers/indices. Maximum
`abs(actual - reference) / max(1e-6, abs(reference))` is **1.47887e-7**, below the
preselected **5e-6** limit. This is not a complete-attention error bound.

## Reciprocal corner case and bounded change

The legacy normalized reciprocal starts with r=1. For normalized mantissa m close
to 2, the exact Newton iteration error squares from `1-m`, whose magnitude is
almost one. Nine iterations can therefore leave a large error. The actual RTL
legacy-seed run measured maximum scaled error **0.999939**, with **5,142 output
observations** exceeding the threshold (observations include stalled cycles).
Its PASS indicates successful defect reproduction, not numerical acceptance.

The new optional initial value 0.75 bounds the initial magnitude to <=0.5 for
m in [1,2). The prototype explicitly enables it; the shared library parameter
default remains false. Iteration count, interface timing and existing PE pipeline
are unchanged. Omitted-parameter and explicit-false generated RTL directories
were byte-for-byte identical. Their archived runs used the earlier test revision
with 13 rejects; final root candidate acceptance additionally tests multiplication
underflow (14 rejects). Source manifests preserve that distinction.

This result identifies a reciprocal corner case. It does not establish that all
previous FSA board outputs were wrong or alter the previously tested images.

## Remaining work

See [interface/reproduction contract](../../prototypes/standard_attention/PV_NORMALIZE.md)
and [archived evidence](evidence/pv-normalize-checkpoint/manifest.json).

Next connect online max/denominator and PV numerator with one transaction lifetime,
then perform final normalization after the last K tile. Histories must be jointly
invalidated on faults and reset. Current PV has full-tile shadow buffering; current
normalization streams output, so late errors require whole-job result discard.
V addressing, DMA, host descriptors, complete causal attention simulation,
physical implementation and real-model/board validation remain outstanding.
