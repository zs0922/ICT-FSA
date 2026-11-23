# Registered online softmax candidate

The first whole-board synthesis exposed a 173-level path from the softmax key
index to weight storage: 38.773 ns estimated data delay against a 6.667 ns clock.
This is pre-placement evidence, not a measured board maximum frequency. The
original full implementation is preserved at
`/tmp/fsa-nm37-standard-implementation.9gSApf` and continues independently.

The candidate separates subtraction, log2(e) conversion, PWL exponentiation,
and denominator FMA with four register boundaries, followed by validation and
commit. INIT and each of the 16 ACCUM iterations now take five clocks instead of
one (68 additional clocks per tile). It keeps the PE, arithmetic operators,
rounding order, PWL64 constants, underflow policy, and external handshakes
unchanged. A dependent denominator update cannot overlap its predecessor.
Pipeline payload registers need no reset: phase resets to zero, all operands
are overwritten before validation/commit, and no output is valid until EMIT.

This is a timing candidate, not a throughput improvement claim. Individual
arithmetic operators remain combinational and may need further pipelining.
Timing and resource acceptance require fresh synthesis and routed reports.

Standalone regression passes 224 tiles / 57,344 weights / 3,584 row recurrences,
4,887 stalled-output checks, 11 rejected transactions, and a new sweep of 86
arithmetic-boundary reset/restart cases. The unchanged exact PWL/FP32 recurrence
oracle passes. Maximum exponent relative error is 1.62536997e-5; ideal
64-tile denominator relative error is 1.39525965e-4 (preset bound 0.002).
See `evidence/softmax-staged/standalone` for logs and source hashes.

Reproduction from this checkout:

```bash
bash prototypes/standard_attention/run_online_softmax.sh
bash prototypes/standard_attention/package_attention.sh /tmp/new-staged-package
bash prototypes/standard_attention/run_packaged_attention.sh /tmp/new-staged-package
bash prototypes/standard_attention/run_captured_attention.sh /tmp/new-staged-package /path/to/verified-qwen-captures
bash prototypes/standard_attention/run_nm37_elaboration.sh /tmp/new-staged-package
# After checking the reported fresh elaboration result:
bash prototypes/standard_attention/run_nm37_implementation.sh /path/to/new-elaboration
```

Whole-core regression passes 29 tiles / 17 final jobs / 6 rejected transactions,
including AXI memory backpressure. The captured Qwen selected heads in all 28
layers pass the unchanged oracle, with identical maximum mixed/absolute errors
(3.38893771e-5 / 1.14830723e-4). Replay takes 151,552 simulation clocks versus
149,571 previously; the difference includes fixture polling/backpressure effects.
Independent Python reference and exact arithmetic readback pass for the first
captured tile (2,048 values). This is not full-model RTL or board execution.

Fresh board elaboration `/tmp/fsa-nm37-attention-elaboration.CSGnoN` passes the
structural review: default legacy RTL unchanged apart from declaration ordering;
standard mode contains one core and one 16x16 PE array. New full implementation
is running at `/tmp/fsa-nm37-standard-implementation.aQCRHA` with the frozen staged
package `/tmp/fsa-package-softmax-staged-01`. Physical results are pending. No new bitstream, board execution, or model-on-FPGA acceptance is
claimed. No old build has been overwritten and no programming is performed.

## Synthesized follow-up (not routed acceptance)

The staged candidate has finished synthesis. Global WNS improves from -32.511ns
to -8.132ns. Worst setup is now PV `feature_reg[1]/C` to
`shadow_reg[14][192]/R`: 14.500ns estimated data delay, 67 logic levels,
3.731ns logic / 10.769ns estimated routing. This replaces the former 173-level
softmax chain as the worst reported setup path. It still fails 150MHz.
TNS is -829072.562ns (139631 failing setup endpoints), so the WNS improvement
alone does not establish timing closure. Hold and pulse-width also fail at this
pre-placement stage: WHS -0.891ns, WPWS -0.102ns. Full implementation continues.

| Synthesized resource | Original chain | Staged softmax | Difference |
|---|---:|---:|---:|
| Total LUT | 435871 | 435832 | -39 |
| FF | 226122 | 228231 | +2109 |
| DSP | 514 | 514 | 0 |
| RAMB36 | 60 | 60 | 0 |

Reports and the complete worst setup path are archived in
`evidence/softmax-staged-synthesis`. The next candidate separates PV operand
selection, FMA evaluation and result validation/commit with registers, retaining
the exact dependent FMA order. Its implementation/regression are separate from
this frozen physical run. No PE arithmetic pipeline is changed.
