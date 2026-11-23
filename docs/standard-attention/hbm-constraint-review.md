# HBM inactive endpoints and external reset

Read-only attempt02 exits 0 on NRHb7C routed DCP, whose original hash remains
unchanged. Attempt01's interrupted repeated net-alias output is retained.

Each inactive HBM interface 1–15 has ACLK and ARESET_N driven by GND. Their
30 READY inputs are driven by vendor LUT1s, not proven direct constant tie-offs.
The absent clocks and asserted resets explain the constant-clock endpoint
findings. Source exposes AXI_00 only. Interface0 instead has DUT clock via BUFGCE,
startup synchronized reset and LUT2 READY drivers. These 30 entries are thus
explainable inactive-interface findings for this exact checkpoint; they are
not evidence of unconstrained active AXI_00 traffic. Recheck the final image.

prst_n flat fanout contains exactly PCIe releaseSync/sync_reg[0..2]/CLR. Source
uses HBMAsyncLevelSynchronizer with ASYNC_REG, SHREG_EXTRACT=NO, asynchronous
assertion and three-stage release. SDC and report_exceptions row90 contain the
prst_n through-path exception, although check_timing reports one no_input_delay
and zero recognized input-delay exemptions. Do not invent a synchronous input
delay: this is asynchronous reset, with no ordinary data-register endpoint in
this netlist. Reset release/CDC and board startup still require acceptance.

Evidence: `evidence/hbm-constraint-inspection`. No constraints changed. These
scoped findings do not waive other CDC warnings or setup failure, and approve
no image.
