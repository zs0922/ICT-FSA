# Bank-swap routed CDC/constraint review — in progress

Applies only to `PFSulk/post_route.dcp`, whose hash is archived with the evidence.
Both read-only HBM and reset diagnostic processes exit0. The checkpoint hash
is unchanged after inspection. No constraint or netlist changes were made.

## Confirmed endpoint and attribute evidence

All15 unused HBM interfaces1–15 have ACLK and ARESET_N driven by GND. Their
30 BREADY/RREADY endpoints use vendor LUT1 drivers; they are not asserted to be
constant directly. Active interface0 uses DUT clock through BUFGCE, the startup
FDCE reset synchronizer and LUT2 READY drivers. The30 unconstrained internal
endpoints are these unused interface READY pins. They do not represent active
AXI00 data paths. Source supports interface0 only.

The one no_input_delay port, prst_n, has exactly three flat endpoints:
PCIe releaseSync/sync_reg[0..2]/CLR. Its asynchronous reset role and through-path
exception are preserved. No fabricated synchronous input delay was added.

The routed XDMA reset-release catcher contains exactly three FDCEs with
ASYNC_REG=1. Its former CDC-8 finding is absent; current CDC-9 count is22.
This confirms the targeted attribute repair survived placement and routing.
It does not waive other reset or PCIe findings.

## Exact differential review, not a blanket waiver

Comparing all Warning/Critical rows, including rule, depth, exception, source,
destination and clock pair, against the repository's historical A110-derived
baseline yields197 current versus196 historical findings:9 added,8 removed.

* Seven changed rows retain destination/rule/clock pair but use
  pcieResetControl/released_reg/C instead of releaseSync/sync_reg[2]/C.
  Generated HBMPLLResetControl.sv must be reviewed as a real reset-controller
  change; this is not automatically an equivalent rename.
* Two added CDC-15 rows target debounce reg_0_reg[13]/CLR, launched by PCIe user
  reset and power-on reset. Current ResetWrangler.sv contains a14-bit saturating
  debounce counter and downstream deglitch/reset catchers. Confirm its recovery
  contract and actual connectivity before acceptance.
* The removed CDC-8 corresponds to the verified ASYNC_REG repair above.

The remaining critical paths terminate in PCIe IP reset/PHY structures or the
board deglitch register. Same historical endpoints alone do not prove safe CDC.
Vendor handshake/data-hold and reset assumptions still need an explicit recorded
review. Full CDC closure and experimental-image export remain pending.

Evidence: `evidence/pv-bank-swap-hbm-reset-review` includes exact baseline diff,
endpoint drivers, reset cells/connections, exceptions/check_timing, fresh CDC
report, tool logs and checkpoint hash. Numerical/model acceptance remains separate.

## PCIe release-controller source and digital check

The generated `HBMPLLResetControl.sv` drives PCIe reset only from a registered
`released` flag. Raw PLL/external reset first asserts the three-stage
HBMAsyncLevelSynchronizer reset asynchronously. Its deassertion then permits
a14-bit qualification counter:10000 monitor-clock edges after the three
synchronizer edges. Any reassertion clears both qualification state and output.
This is intentional qualification logic, not an equivalent register rename.
At the configured100MHz monitor clock, the count corresponds to100us after
synchronizer release; it is not an assertion of a complete PCIe startup duration.

New directed test compiles the **exact generated RTL from this implementation**.
`BP5fuC` exits0,55134 checks across4 completed qualification episodes, covering
3+10000 release edges, clock-stopped asynchronous assertion, qualification
interruption and overlapping reset causes. All frozen hashes independently pass.
See `evidence/pv-bank-swap-pcie-reset` and reproduce with:

```bash
bash prototypes/standard_attention/run_generated_pcie_reset.sh /absolute/path/to/design/rtl
```

This closes the digital behavior question for the changed launch register.
It does not certify recovery/removal at vendor destination flops, analog CDC,
or live PCIe retraining. Those remain part of the endpoint review; no exception
was added to hide the seven changed source rows.
