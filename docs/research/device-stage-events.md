# SA01 leaf-stage events: measurement contract v1

This is a **read-only observation interface**, not a scheduling change. It decodes
existing leaf states, phase registers and handshake signals; none of the new
signals feeds an algorithm, register enable, ready/valid condition or payload.
The interface is sampled immediately before a rising clock edge. Reset forces
all observation signals to zero. Events describe that cycle's existing state;
a bad transaction accepted in cycle t is a progress event in t and becomes a
fault event in t+1. The observers add no payload or control registers.

## Encoding and aggregation

Each leaf has one `perf_class[2:0]`, so the categories are mutually exclusive and
exhaustive for every cycle (including idle/reset). Every decoder has a default
fault classification. Code 7 is reserved and must never occur. When accumulating
a chosen N-cycle window, the seven class counts **for each leaf separately** must
sum to N. Counts across different leaves must not be added to infer elapsed time:
leaves can overlap and can wait for each other.

| Code | Meaning | What it does not establish |
|---:|---|---|
| 0 | Idle or reset | Does not establish that the whole accelerator is idle |
| 1 | Scheduled progress: descriptor/data handshake, arithmetic launch/result capture/commit | Not necessarily a new useful floating-point operation |
| 2 | Required leaf input is absent | Does not by itself identify HBM latency; upstream compute or control can be responsible |
| 3 | Arithmetic pipeline/feedback scheduling wait | Arithmetic can still be executing; this is not an arithmetic-idle measurement |
| 4 | Leaf output is valid and its sink is not ready | Sink may be another compute stage rather than an AXI writer |
| 5 | Control/preparation phase | Intentional validation, buffer prefetch or publishing; not necessarily removable overhead |
| 6 | Fault or unrecognized state | Does not indicate an automatically recoverable condition |

`perf_arith_active` is a separate **arithmetic scheduling residency flag**. It
means the leaf is occupying its arithmetic sequence, including fixed feedback
latency and the documented commit phases. It is not a clock-gating, transistor
switching, DSP-enable or useful-FLOP measurement. Thus class 3 and
`perf_arith_active=1` are expected together. Arithmetic blocks may also evaluate
held inputs outside their occupied sequence; this flag does not claim otherwise.

At `controller_attention`, `memory_controller_attention`,
`writeback_controller_attention` and `autonomous_attention`:

| Stage | `perf_stage` bits | `perf_arith_active` bit |
|---|---|---:|
| Score finalization | 2:0 | 0 |
| Online softmax | 5:3 | 1 |
| PV numerator | 8:6 | 2 |
| Final normalization | 11:9 | 3 |

`controller_score_finalize` exposes its leaf's class and scalar residency flag;
`controller_online_softmax` exposes the lower six class bits and two flags.
Connections are explicit, including below instances that otherwise use `.*`.
Raw leaf events are not overridden by an ancestor's aggregate error or flush;
the root collector must define and record its accepted-job/error/reset window.
A fault in an ancestor does not imply every child has entered its FAULT state.

## Exact leaf definitions

**Score finalization (`score_finalize.sv`)**

| Existing state | Class | Arithmetic residency |
|---|---|---|
| IDLE | 1 on accepted begin, otherwise 0 | 0 |
| CAPTURE | 1 with input valid, otherwise 2 | 0 |
| MULTIPLY | 3 for `arithmetic_age<2`; 1 on result capture (`age==2`) | 1 |
| COMMIT | 5: validate scaled result, update maxima and score storage | 0 |
| PREFETCH | 5: load next output payload | 0 |
| EMIT | 1 on transfer, otherwise 4 | 0 |
| FAULT/default | 6 | 0 |

The 16 scale FMAs are not QK-array arithmetic. CAPTURE includes waiting for
cross-slice score generation, so this leaf alone cannot measure QK utilization.

**Online softmax (`online_softmax.sv`)**

IDLE, CAPTURE and EMIT use the same handshake rules above. VALIDATE is class 5.
INIT/ACCUM always assert arithmetic residency; phases 0, DELTA_PHASE,
BASE2_PHASE, EXP_PHASE, SUM_PHASE and COMMIT_PHASE are class 1; other phases are
class 3. The phase constants are the RTL's compile-time schedule, rather than
hard-coded observation values. In the integrated pipeline the capture phases
are 2, 5, 9 and 12, and the commit phase is 13; phase 0 starts the sequence.
The combinational variant has no intervening class-3 phase. FAULT/default is 6.

INIT rescales prior denominator state; ACCUM processes one key's exponential
weight and denominator update. A phase classified as progress can capture an
intermediate result rather than launch a new independent operation.

**PV numerator (`pv_accumulate.sv`)**

IDLE is begin-progress or idle. WEIGHTS is input-progress or missing weight;
VALUES is input-progress or missing V. SCALE and ACCUM assert arithmetic
residency in every phase: phase 0 loads operands (class 1), phases 1 and 2 wait
for the FMA pipeline (class 3), phase 3 captures the result (class 1), and phase 4
validates/commits it (class 1). PREFETCH is class 5; EMIT is transfer or class 4;
FAULT/default is class 6.

`perf_mac_issue` is asserted **only in ACCUM phase 0**. Each assertion represents
one scheduled 16-lane PV FMA group; SCALE is excluded. `perf_mac_lanes[4:0]` equals
`popcount(rows & keeps[key_index])` during that issue and is zero otherwise.
It counts semantically enabled query/key lanes even if their operands happen to
be zero. The hardware still launches the scheduled group if the count is zero.
This is an operation eligibility count, not a count of nonzero products.

For value_dim=16, there are exactly 16 keys × 16 features = **256 group issues**
in a complete successful tile. SCALE+ACCUM arithmetic residency is
17 × 5 × 16 = **1,360 cycles**, of which 17 × 2 × 16 = **544 cycles** are class 3.
A full 16-query unmasked tile has 4,096 enabled MAC lanes; a one-query tile has
256, assuming all 16 keys are valid. These counters distinguish occupied
pipeline time, issue rate, and lane eligibility instead of calling all three
“utilization.” Only PV arithmetic is counted here; QK, scale, exp and reciprocal
require their own conventions before reporting aggregate FLOPs.

**Normalization (`normalize.sv`)**

IDLE is begin-progress or idle. RECIP on an invalid row is class 5 and residency
0; on a valid row it asserts residency and is class 3 until reciprocal_valid,
then class 1. STREAM uses this priority:

1. `out_valid && !out_ready`: class 4.
2. Any accepted input or output transfer: class 1.
3. More input required and `!in_valid`: class 2.
4. Otherwise: class 5.

This avoids double-counting a missing next input when an older result is blocking
its acceptance. With the product pipeline enabled, PRODUCT asserts residency:
product_age<2 is class 3 and result capture is class 1; PUBLISH is class 5.
Without that pipeline, arithmetic residency is only the accepted input cycle in
STREAM. FAULT/default is class 6. Reset suppresses all events even where legacy
ready outputs are not explicitly reset-gated.

## Validation and limits

Run the isolated event contract test:

```bash
python3 prototypes/standard_attention/test_device_stage_events.py
```

It exercises real leaf FSMs using explicitly named **arithmetic protocol stubs**;
it is not floating-point equivalence or numerical validation. It covers begin,
input starvation, fixed pipeline wait, output backpressure, control phases,
fault/reset, PV group issue count and masked lane count. Both normalization
compile-time variants are compiled. Temporary build/test logs are retained
under the printed `/tmp/sa01-stage-events-*` directory. Existing generated-
arithmetic numerical regressions are still required by integration acceptance.

These four leaves do not measure AXI service time, host MMIO gaps, QK wavefront
occupancy, or energy. Root-level timestamps and bus counters must be correlated
with these events before assigning an end-to-end stall cause. Observation logic
may affect physical placement/routing despite having no functional feedback;
resource overhead and timing must be measured in a new implementation, not
assumed to be zero. No new bitstream or board performance is claimed here.
