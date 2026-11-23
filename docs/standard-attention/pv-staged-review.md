# PV operand/result register candidate

After staging softmax, synthesis WNS is -8.132ns. The worst path is PV feature
selection through FMA and numeric validation to shadow storage control. See
`softmax-staged-review.md` for the complete pre-placement evidence.

This candidate registers selected FMA operands, then registers the FMA result
and underflow indication, then validates and commits. SCALE and each of 16 ACCUM
iterations now take three clocks instead of one: 34 additional clocks per value
feature, or 4352 per d128 value tile. The accumulator recurrence and all floating
operations are unchanged. No PE datapath/pipeline changes are made. This is a
frequency candidate with increased cycle latency, not a throughput claim.

Feature/key/state remain stable throughout all three phases. Phase resets to
zero; intermediate operands/results are overwritten before use. Shadow/history
still commit only under the existing task/output ownership rules. Arithmetic
errors fail closed before publication. No pipelined overlapping updates of a
dependent numerator are allowed.

Standalone validation passes 148 tiles, 55040 output words, 4920 stalled checks,
26 rejected transactions and 82 resets. This includes 51 new reset/restart
positions covering SCALE and all key accumulations. Strict FP32 `std::fma`
recurrence checks and existing underflow/overflow rejection tests are unchanged.
Evidence: `evidence/pv-staged`; result `/tmp/fsa-pv-accumulate.RJI45c`.

A fresh combined package is being generated at
`/tmp/fsa-package-softmax-pv-staged-01`. Whole-core and physical validation are
pending. The existing softmax-only implementation and Qwen replay use frozen
packages and continue unchanged. Do not treat this standalone result as full
model, interconnect or board acceptance.

```bash
bash prototypes/standard_attention/run_pv_accumulate.sh
bash prototypes/standard_attention/package_attention.sh /tmp/new-pv-staged-package
bash prototypes/standard_attention/run_packaged_attention.sh /tmp/new-pv-staged-package
```

## Integrated follow-up

Combined package generation/lint passes. Whole-core AXI-Lite/AXI regression
passes 29 tiles, 17 final jobs and six rejected transactions with unchanged
maximum true-exp mixed error 2.57985208e-5. Fixture runtime is 144373 cycles,
compared with 83977 for softmax-only staging; do not interpret this as improved
throughput. Board elaboration and structural audit pass: default legacy remains
unchanged apart from structural ordering, standard mode has one 16x16 array.
Evidence: `evidence/pv-staged-integrated`.

Before scheduling another full-board implementation, an isolated registered
FP32 FMA is being placed/routed to determine whether the remaining arithmetic
operator itself needs internal stages. `measure_pv_fma.sh` consumes the actual
current-source generated `PVArithmetic.sv`, registers all operands/results,
constrains the internal clock to 6.667ns and excludes external I/O. It uses the
same device but has neither board congestion nor board clock/I/O constraints;
its report cannot establish whole-board frequency or acceptance. Existing full
implementation runs remain active and untouched.

## Measured limitation and next internal-pipeline candidate

Selected real Qwen heads (28 layers, short prefill) also pass for the three-phase
PV version: mixed error 3.38893771e-5, absolute error 1.14830723e-4, unchanged from
the softmax-only version. Fixture cycles increase 151552 -> 273457. Independent
Python FP64/reference and arithmetic readback checks pass for the first capture.
Evidence: `evidence/pv-staged-qwen`.

The isolated combinational FMA, with registered input/output and completed
routing, **fails** 150MHz: WNS -2.467ns, data delay 9.117ns, 47 logic levels
(3.586ns logic / 5.531ns routing). The worst path is `ar_reg[26]/C` to
`underflow_reg/D`. Hold/pulse-width pass within this isolated fixture. It uses
1371 LUTs, 129 FFs and 2 DSPs. This is evidence that register cuts outside the
operator are insufficient even before board congestion; it is not a whole-board
maximum frequency estimate. Reports: `evidence/pv-fma-unpipelined`.

A follow-up exposes the existing RawFloat_FMA `nStages=2` option through FMA with
a default of zero, and enables it only for PVArithmetic. PV now explicitly waits
for those two stages before capturing and validating the result. Existing PE
callers retain the zero default. The reset boundary sweep expands to 85 positions.
This candidate passes standalone regression: 182 tiles, 63744 output values,
6026 stalled checks, 26 rejected transactions and 116 resets, including all 85
arithmetic boundary aborts. Evidence: `evidence/pv-internal-staged`. Integrated
and isolated timing tests are running; no new timing acceptance is claimed yet.

## Two-stage FMA isolated route and integrated regression

With the same 6.667ns OOC clock/device/fixture, the internally pipelined FMA
finishes routing with 1560/1560 routable nets routed and zero routing errors.
Setup WNS is +0.613ns (TNS 0), hold WHS +0.049ns, pulse-width slack +3.058ns.
The worst data path is 6.035ns / 24 logic levels from the internal after-add
register to underflow output. This passes the isolated timing summary, not board
constraints, CDC, congestion or whole-accelerator acceptance.

| Isolated routed resource | Combinational FMA | Two internal stages |
|---|---:|---:|
| LUT | 1371 | 995 |
| FF | 129 | 401 |
| DSP | 2 | 2 |
| WNS at 6.667ns | -2.467ns | +0.613ns |

Integrated regression passes 29 tiles / 17 final jobs / six rejects with
unchanged true-exp mixed error 2.57985208e-5. Its fixture uses 204713 cycles versus
144373 for external-only PV staging and 83977 for softmax-only staging. This
increase must be included in later wall-time/throughput evaluation. Board
elaboration and structural review again pass, including unchanged default legacy
structure and one standard 16x16 array. Evidence: `evidence/pv-fma-pipelined`.

A new full board implementation is active at
`/tmp/fsa-nm37-standard-implementation.uddmtd`, using the frozen elaboration
`/tmp/fsa-nm37-attention-elaboration.hTz5Jf` and package
`/tmp/fsa-package-softmax-pv-internal-01`. A new all-head/three-decode replay of
1,792 captured Qwen cases is active at `/tmp/fsa-captured-attention.sWZ0CD`.
These are not yet accepted. Earlier implementation/replay outputs remain intact.

## Whole-board synthesis after PV internal stages

The frozen `uddmtd` run has now completed synthesis. Reports are preserved in
`evidence/pv-internal-synthesis` with hashes. These are estimated, pre-placement
paths, not routed acceptance.

| Whole-board synthesis | Softmax external staging | Plus PV internal stages |
|---|---:|---:|
| WNS (ns) | -8.132 | -4.803 |
| Setup failing endpoints | 139631 | 7040 |
| Total LUT | 435832 | 430063 |
| FF | 228231 | 236524 |
| DSP | 514 | 514 |
| RAMB36 | 60 | 60 |

The new worst setup path runs from online-softmax `base2_reg[0][9]` to
`exp_value_reg[0][23]`: 11.270ns data delay, 50 logic levels, 4.456ns logic and
6.814ns estimated routing. This confirms the bottleneck moved away from PV to
EXP2; it does not establish that every PV path meets routed timing. Hold WHS
is -0.891ns and pulse-width slack -0.102ns at this stage. No timing pass is
claimed. The later all-arithmetic candidate already adds internal softmax,
normalization and score-finalization stages and is being implemented separately.

## Frozen PV-internal all-head replay completion

`/tmp/fsa-captured-attention.sWZ0CD` now completes with exit 0 and post-run source
verification: 1792 cases/jobs (28 layers, 16 heads, short prefill plus three decode
steps), mixed error 5.75202911e-5 and absolute error 1.14830723e-4. These agree
with the earlier softmax-only replay; fixture cycles increase from 9567861 to
25167690. Internal pipelining's increased scheduling latency is real and must
not be reported as a throughput win merely because timing improves.

The independent first-capture FP64 reference has mixed error 8.49088860e-7;
Python readback agrees with that capture's arithmetic oracle exactly. Evidence:
`evidence/pv-internal-all-heads` (large source/result logs compressed and hashed).
This certifies the frozen `/tmp/fsa-package-softmax-pv-internal-01` replay only,
not the later all-arithmetic/QK pipeline packages, closed-loop model or board.
