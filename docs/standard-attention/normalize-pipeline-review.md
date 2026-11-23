# Reciprocal FMA pipeline experiment

The arithmetic-path diagnostic identifies a long normalization chain from the
denominator through reciprocal arithmetic to controller enable. Its restored
checkpoint lacked clock groups, so this is a candidate selected for additional
measurement, not proof of a particular setup violation.

`NormalizeArithmetic` now accepts an optional reciprocal FMA stage count (0 or
2). Both `RawFloat_FMA.nStages` and `Reciprocal.fmaLatency` use that value so the
Newton-Raphson recurrence waits for each dependent result. The default remains
zero, including the integrated controller; running frozen packages/builds are
unchanged. The 16 final numerator multipliers remain combinational. No PE or
numerical-operation-order change is made.

Both modes pass the same 120 normalization transactions (133120 output words),
14 invalid-input/underflow rejects and division-error checks. Maximum scaled
error is 1.47887e-7 for each. Random stream backpressure, live descriptor
mutation, output stalls and consecutive calls are covered by the fixture.

The new abort sweep resets at every arithmetic age in the first and final
reciprocal lane: 38 cases for zero stages, 114 for two stages. Each abort waits
for possible stale completion, then starts a different denominator, verifies
all output values and indices with backpressure and checks completion. Both
sweeps pass. The fixture wait bound scales with 19 dependent FMA operations per
lane and the selected latency; numerical thresholds are unchanged.

The test's total cycle counts differ partly because the two-stage run exercises
more abort cases: 82958 (zero stages) and 387262 (two stages). They must not be
used as an accelerator throughput comparison. For one valid lane, reciprocal
preparation itself changes from 19 to 57 cycles.

Results: `/tmp/fsa-normalize.zb7NFy` and `/tmp/fsa-normalize.ofdWOO`; evidence in
`evidence/normalize-reciprocal-{0,2}stage`. Earlier failed C++ compile attempts
`bNDHxh` and `wQHKn6` are preserved; the test used unsupported range iteration
over Verilator wide vectors, corrected to explicit indices before these reruns.

```bash
FSA_NORMALIZE_FMA_STAGES=0 bash prototypes/standard_attention/run_normalize.sh
FSA_NORMALIZE_FMA_STAGES=2 bash prototypes/standard_attention/run_normalize.sh
bash prototypes/standard_attention/measure_normalize.sh /path/to/generated/NormalizeArithmetic.sv
```

The measurement wrapper registers inputs and outputs, excludes external I/O and
runs synthesis/place/route at 6.667ns on the NM37 FPGA part. These isolated runs
are pending at `/tmp/fsa-normalize-timing.6n9vwC` (zero stages) and
`/tmp/fsa-normalize-timing.f1uGIn` (two stages). Their results do not establish
whole-board timing. Integration is deliberately unchanged until these results
and the constrained board diagnosis are inspected.

## Routed measurements: reciprocal-only cuts are insufficient

Both isolated measurements completed routing with zero routing errors:

| Reciprocal stages / product stages | WNS | WHS | LUT | FF | Worst path |
|---|---:|---:|---:|---:|---|
| 0 / 0 | -2.431ns | +0.075ns | 14213 | 1681 | reciprocal counter -> reg_p exponent, 9.078ns / 42 levels |
| 2 / 0 | -1.286ns | +0.045ns | 15944 | 1915 | factor input -> final product, 7.933ns / 36 levels |

Pulse-width slack is +3.058ns in both. Neither passes 150MHz. Archive:
`evidence/normalize-timing-0stage` and `evidence/normalize-timing-reciprocal2`.

A new optional `FSA_NORMALIZE_PRODUCT_STAGES=2` also pipelines the final
multipliers. The controller captures accepted numerator/index, deasserts ready,
waits two arithmetic stages and validates before publishing. Pending outputs
still obey backpressure; completion remains tied to the final output handshake.
The accepted input is retained for underflow checks, so changing live input
cannot corrupt validation. All defaults remain zero until integration acceptance.

Initial 2/2 regression at `/tmp/fsa-normalize.WTzBNY` passes 120 transactions,
133120 words, 14 rejects and 114 reciprocal aborts; max scaled error 1.81628e-7.
The random stimulus depends on timing, so its maximum need not be numerically
identical to the shorter fixture. The oracle and tolerances are unchanged.
A fresh run adds four product-boundary reset/restarts and explicit post-handshake
input mutation. That run and a zero-stage control rerun are pending, as is routed
measurement `/tmp/fsa-normalize-timing.fsfm9d`. No integrated 2/2 timing claim.

The expanded 2/2 run now passes all checks at `/tmp/fsa-normalize.mC27io`,
including four product-boundary abort/restarts and changing numerator to 99
immediately after acceptance while expecting the captured 1/2 result. All
114 reciprocal abort/restarts also pass. The zero-stage control at
`/tmp/fsa-normalize.4AhJaP` passes unchanged numerical checks and 38 reciprocal
aborts. Both finish with exit 0 and verified source hashes. Evidence:
`evidence/normalize-full-pipeline` and `evidence/normalize-full-control`.
The new isolated physical measurement remains pending.

## Full arithmetic pipeline isolated timing passes

The 2/2 isolated route at `/tmp/fsa-normalize-timing.fsfm9d` finished with exit 0
and verified frozen inputs. All 20465 routable nets are fully routed, zero routing
errors. At 6.667ns the final WNS is +0.996ns (TNS 0), WHS +0.039ns (THS 0),
pulse-width slack +3.058ns. Worst path is internal reciprocal after-add register
to reg_p mantissa reset, 5.552ns / 19 logic levels. Resources are 13989 LUT,
4252 FF and 34 DSP. This includes the artificial registered-input/output fixture;
it cannot be substituted for complete board resources or timing. External I/O
is excluded. Evidence: `evidence/normalize-timing-full`.

This supports integrating both reciprocal and product stages, as selected in
`ControllerAttentionParts`; the complete arithmetic candidate still needs its
own integrated numerical regression, timing and board acceptance.
