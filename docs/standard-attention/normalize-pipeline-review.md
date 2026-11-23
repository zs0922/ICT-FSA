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
