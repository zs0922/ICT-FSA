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
