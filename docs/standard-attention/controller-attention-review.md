# Controller-to-attention prototype review

Baseline: `376f5422`. This checkpoint joins the previously accepted score/online,
PV and normalization modules. It keeps the existing PE pipeline depth and shared
library default behavior, and uses new output directories for every run.

## What changed

`controller_attention.sv` owns an entire key-tile lifetime. Actual controller
commands fetch Q/K from scratchpad, the 16x16 PE mesh computes FP32 partial dots,
then scaling/masking and online softmax feed FP32 PV. Intermediate key tiles
update internal numerator history without exposing final output. The last key
tile feeds the numerator through reciprocal normalization and emits attention
values. V still enters through an external FP32 simulation stream.

The wrapper prevents new work between the different internal commit points.
A failure after online state has committed makes the whole wrapper unusable until
reset; it cannot resume with a stale numerator and new denominator. A final
context cannot be continued accidentally. Fresh jobs must start at key zero and
last_tile must agree with KV bounds. Empty KV is represented by one masked tile.

A unified Chisel elaboration emits the mesh and all FP32 arithmetic, preventing
separately generated FMA module-name collisions. PV's integrated-only macro omits
clock/reset ports that the compiler removes from its combinational child; the
standalone interface remains unchanged.

## Independent review

A separate agent reviewed alpha/max/denominator stability, first-beat handshake,
last-output ownership, global fault gating and generated arithmetic naming.
No additional RTL correction was required by that review. Numerical tests and
frozen-source acceptance, rather than this review alone, determine acceptance.

## Scope

See [reproduction and protocol](../../prototypes/standard_attention/CONTROLLER_ATTENTION.md).
Final attention values cover one block of up to 16 queries per context, across
all key tiles. This is not full-model execution or the complete production FSA
system: command frontend, V memory fetch, GQA/KV scheduling and host integration
remain to be implemented. No physical timing, resource, performance or bitstream
claim follows from these tests.

The ideal reference uses true exponential and the same FP32 sliced QK scores as
RTL. It does not replace a model-level accuracy comparison against full FP32
PyTorch matmul. The test threshold is a mixed absolute/relative output error
`abs(actual-reference)/max(1,abs(reference)) < 0.002`, fixed before execution;
intermediate PV additionally requires bitwise FMA-oracle equality.

## Frozen-source acceptance

Integrator run `/tmp/fsa-controller-attention.HIv19a` exited zero, including final
source hash verification. Separate unchanged-interface PV regression
`/tmp/fsa-pv-accumulate.fTz8YE` also passed: 97 tiles, 41,984 words and 26 rejects.
[Archived logs, source hashes and manifest](evidence/controller-attention-checkpoint/manifest.json).

| Integrated metric | Result |
|---|---:|
| Completed key tiles | 101 |
| Completed final attention tasks | 27 |
| Final FP32 words from successful tasks | 24,832 |
| Rejected cases | 9 |
| Explicitly aborted tiles | 3 |
| Output backpressure checks | 1,365 |
| Maximum true-exp mixed output error | 2.57985208e-5 |
| Maximum true-exp absolute output error | 3.31233497e-5 |

Observed counters also include deliberately aborted transactions: 54,272 numerator
words, 25,072 final output words, 26,368 weight words, 55,552 raw PE score checks
and 111,104 scratchpad-data checks. The 25,072 final-word count includes **240
words discarded** when reset occurs before the last feature is accepted; those
words are not credited to a successful task. Fixture length is 116,229 cycles,
including backpressure and resets; this is not a hardware performance estimate.

Coverage includes head dimensions 16/64/128, QK dimension 64 with V dimension 16,
a fixed-Q 64-key-tile stream (KV length 1021 with a masked tail), causal and
noncausal operation, query/KV unequal lengths, partially/all-invalid query rows,
empty KV and fresh context reuse. The long stream covers one query block across
1024 key slots, not all query blocks of a 1024-by-1024 attention workload.

Rejection tests cover invalid dimensions/ranges, missing continuation history,
fresh tasks skipping the key prefix, premature or omitted last markers, reuse of
a completed context, value-dimension changes on continuation and nonfinite V.
The nonfinite V test faults after online softmax has advanced and proves that
continuation is blocked until global reset. Separate resets during in-flight work
and the final stalled normalized output are followed by successful fresh tasks.

No RTL correction was needed after initial integrated simulation. Test coverage
was expanded before this final independent rebuild. A preliminary diagnostic
reused generated RTL to debug the expanded testbench; it is not the archived
acceptance run. Source and output provenance for acceptance are retained above.
