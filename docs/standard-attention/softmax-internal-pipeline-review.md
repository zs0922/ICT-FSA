# Optional internal softmax arithmetic pipeline

The constrained softmax-only synthesis checkpoint shows EXP2 setup slack
-4.803ns at 6.667ns, with 11.270ns estimated data delay. External operator
registers alone are insufficient for this path. This experiment enables the
existing RawFloat_MulAddExp2 pipeline (one operand stage plus two FMA stages)
through a default-false public MulAddExp2 option. Difference, log2(e) conversion
and accumulation FMA each use two internal stages. Existing callers, PE and the
integrated controller retain their defaults; this is not yet the board design.

The standalone controller captures delta/base2/exp/sum in phases 2/5/9/12 and
validates/commits in phase 13. Operands and row/key index are held until commit.
EXP2 already delay-matches its integer exponent and mode by three cycles; the
external zero/underflow policy reads stable delta/base2. No numerical constants,
rounding order or error thresholds changed. One recurrence uses 14 clocks
instead of five. These added cycles must enter later performance comparisons.

Both modes pass the strict arithmetic recurrence checks, exponential relative
bound 5e-5 and denominator bound 0.002. Internal pipeline results:
377 tiles, 96512 weights, 6032 row recurrences, 3126 stalled checks, 11 rejects,
239 arithmetic-boundary reset/restarts. Maximum exponential relative error is
1.62536997e-5; 64-tile rising-max denominator error is 1.39525965e-4, identical
to the control run. The control covers 224 tiles, 57344 weights, 3584 recurrences,
4887 stalls, 11 rejects and 86 reset/restarts. Total test cycle counts include
different numbers of reset tests and are not throughput measurements.

Results: `/tmp/fsa-online-softmax.Xn8s9U` (internal pipeline enabled) and
`/tmp/fsa-online-softmax.Xy6nET` (control), both exit 0 with post-test source hash
verification. Archived in `evidence/softmax-internal-{on,off}`.

```bash
FSA_ONLINE_INTERNAL_PIPELINE=true bash prototypes/standard_attention/run_online_softmax.sh
FSA_ONLINE_INTERNAL_PIPELINE=false bash prototypes/standard_attention/run_online_softmax.sh
```

This option is currently standalone-only. Integration must enable matching
arithmetic/controller settings and retain the arithmetic clock connection (the
old integrated combinational operator prunes it). Whole-core, real-capture and
physical tests are required before adoption. No new bit or board timing claim.

## Integrated candidate

ControllerAttentionParts and ControllerOnlineParts now explicitly select the
pipelined operator. `FSA_INTEGRATED_ONLINE` selects the matching 14-phase schedule
and preserves the arithmetic clock; only its unused reset port is omitted in
the integrated elaboration. Standalone default/optional selection is unchanged.

Fresh package `/tmp/fsa-package-softmax-internal-pv-01` passes source verification
and lint, 59 modules, bundle SHA256
`9095bb9069b4cfadf041851d812f9b60b4690f392a2e15c70426f8397a93458b`.
It combines the accepted standalone online pipeline with the existing PV
internal pipeline; reciprocal normalization is still at zero stages.
Whole-core regression is running at `/tmp/fsa-packaged-attention.4KaW4g` and board
elaboration at `/tmp/fsa-nm37-attention-elaboration.wUuOMJ`; neither is accepted
yet. Older full-board and all-head capture jobs retain their frozen inputs.
No further full-board implementation is started while known normalization and
score-finalize timing candidates remain under investigation.

The integrated candidate now passes whole-core regression: 29 tiles, 17 final
jobs, six rejected transactions, unchanged true-exp mixed error 2.57985208e-5.
The same fixture uses 209648 cycles versus 204713 with PV-only internal staging.
Board elaboration and structural review pass: unchanged default legacy structure
apart from ordering, one standard 16x16 array, original control/memory widths.
Evidence: `evidence/softmax-internal-integrated`. This is not timing or board
execution acceptance; normalization/score-finalize work remains.
