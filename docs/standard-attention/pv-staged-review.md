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
