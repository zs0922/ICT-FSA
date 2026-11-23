# NM37 XDMA reset-release attribute diagnosis

Read-only inspection `/tmp/fsa-reset-chain-audit01` exits 0 against the preserved
all-arithmetic `NRHb7C` routed DCP. Its original SHA256 is unchanged after
inspection. This checkpoint already fails setup; this review cannot approve it.

The reported CDC-8 destination is
`wrangler/nodeOut_reset_catcher_2/io_sync_reset_chain/output_chain/sync_2_reg/CLR`.
Actual cells `sync_0_reg`, `sync_1_reg`, `sync_2_reg` are FDCEs with empty
ASYNC_REG and DONT_TOUCH properties. All are at SLICE_X116Y9. They share clock,
asynchronous clear and constant-one CE; constant one feeds sync_2/D and the chain
is sync_2/Q -> sync_1/D -> sync_0/D. The final output drives s_axi_aresetn.
Generated RTL independently shows the same asynchronous assertion and three-edge
release. Evidence: `evidence/reset-chain-inspection`.

A targeted `annotate_reset_chain.tcl` checks cell type, connectivity, common
clock/reset/enable and constant-one input before applying ASYNC_REG to these
three cells only. It adds no false path or clock-group exception. Validation
is running against a separately opened checkpoint in memory, with a fresh CDC
report; no checkpoint is written. The helper is not yet wired into production
implementation, and current frozen runs do not include it. Even if this changes
CDC-8 classification, fresh implementation and CDC/DRC/timing review remain
necessary; PCIe vendor critical findings and unconstrained HBM ports are not
waived by this repair.

## Attribute experiment accepted; new physical run pending

The isolated Vivado experiment exits 0 and passes every connectivity guard.
CDC-8 count changes from one to zero, CDC-9 from 21 to 22; other summary counts
remain CDC-3=77, CDC-7=7, CDC-10=2, CDC-11=16, CDC-15=172. The original DCP hash
is unchanged. Evidence: `evidence/reset-chain-annotation`. This is an in-memory
attribute/classification experiment, not re-placement or timing acceptance.

New implementation launches now freeze the annotation helper into inputs.json,
apply it after synthesis and before optimization/placement, and save a separate
post_synth_reset_attributes checkpoint. The original post_synth is retained.
A fresh score-prefetch build is launched using the accepted oQj1lV elaboration;
see `/tmp/fsa-score-prefetch-resetattrs-impl-launch01.log` for its independent
output. Older live builds retain their original scripts and attributes.

The new physical output is `/tmp/fsa-nm37-standard-implementation.9r4ob4`.
Its inputs.json hashes include both implement.tcl and annotate_reset_chain.tcl
and have been checked against the frozen files. Synthesis and downstream
acceptance remain pending; no old implementation is relabeled as repaired.

## Fresh synthesis integration

9r4ob4's actual synthesized netlist passes all helper structure guards; all
three FDCE ASYNC_REG assignments verify and post_synth_reset_attributes.dcp
is written separately from vendor post_synth. The build proceeds to optimization.
Evidence: `evidence/reset-attributes-synthesis` (bounded log excerpt, not a
claim the whole build is terminal). Synthesis resource counts match unannotated
score-prefetch yODsPs: LUT413902, FF265569, DSP514, RAMB36=60. Setup WNS+0.303
but hold-0.891 and pulse-0.102 remain synthesis failures. Final placement,
routed timing and CDC must be checked; attributes do not prove physical closure.
