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
