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

## Vendor source review: what the findings represent

The source identities in `evidence/pv-bank-swap-vendor-cdc` refer to the IP
actually generated in PFSulk, not another Vivado/IP release. Vendor RTL is
left unchanged and is not copied into the repository.

* **144 CDC-15 frequency-counter bits:** eight lanes each capture an18-bit
  counter. In `gtwizard_ultrascale_v1_7_gtye4_cal_freqcnt.v`, the reference
  domain drives a measurement enable through two ASYNC_REG flops into the
  measured-clock domain. That counter advances only while enable is asserted
  (once per four measured-clock edges). The reference FSM ends measurement,
  waits in HOLD until its counter reaches15, then samples the stopped counter
  in UPDATE; DONE is issued later. Its parent calibration FSM consumes the
  result only after DONE. This is a bounded settling-time protocol, **not**
  a general per-bit synchronizer or an acknowledged asynchronous data transfer.
  Acceptance requires the measured clock to provide enough edges to propagate
  enable-low before UPDATE. A stopped/restarting measured clock is a separate
  calibration/retry assumption; the source alone does not prove arbitrary
  clock-stoppage safety. Actual routed clock/enable connectivity is being checked.
* **16 CDC-11 lane fanout findings:** eight lane-local chains for each of two
  level controls (rate[1] and MAC-in-detect). The per-lane consumers are CDR and
  receiver-termination state machines; each uses the vendor `sync_cell` chain
  with ASYNC_REG and shift-register extraction disabled. Independent chains can
  observe a transition on different cycles, so this is not evidence of a single
  coherent eight-lane sampled word. No FSA data is crossing this structure.
  Routed chain depth/attributes and clocks are being checked separately.
* **Two CDC-10 reset findings:** the vendor combines reset/link-state conditions
  before `XPM_CDC_ASYNC_RST` (two destination sync stages), then registers the
  resulting user reset/link-up signal. They describe combinational reset causes,
  not a missing synchronizer on FSA payload. The generated qualified external
  reset test covers its input controller, not all hot-reset/link transitions.
* **Seven CDC-7 findings:** five terminate in vendor PCIe asynchronous-reset
  registers and two in the board deglitch register. The former include PIPE rate
  and speed-change state and the user/PIPE MAC-detect logic. The latter implement
  asynchronous assertion followed by debouncing and domain-specific reset
  catchers. These are explicit reset paths, not ordinary data synchronizers.

The28 debounce CDC-15 rows are two asynchronous causes reaching14 counter CLR
pins. The new counter bit accounts for the two added rows; it does not introduce
another data bus CDC. However, downstream reset catchers do not by themselves
prove the counter's release meets recovery/removal. Retain this startup assumption
and verify the actual reset sequence; do not label all CDC warnings waived merely
because routed setup/hold passes. Experimental bring-up and production CDC closure
remain distinct acceptance scopes.

## Routed vendor inspection result

`inspect_vendor_cdc.tcl` completed read-only (exit0); the original routed DCP
SHA256 is unchanged. All16 lane-local chains have four FDRE stages each,
ASYNC_REG=1 and10ns destination clocks. Each stage1–3 D pin is directly driven
by the preceding stage Q. Stage0 crosses hierarchy and is identified by the
separate CDC report; this diagnostic does not claim its local net listing is a
flat fan-in traversal.

All144 frequency-result flops use10ns clocks. All16 enable synchronizer flops
have ASYNC_REG=1 and5ns clocks; all144 measured-counter flops also use5ns clocks.
The48 HOLD counter bits use10ns clocks. Under these declared running clocks,
the16-reference-edge settling interval is160ns, exceeding the two measured-edge
synchronization latency (10ns nominal, plus phase uncertainty and the final
counter update). This supports the vendor protocol for normal calibration;
it is not a guarantee for arbitrary clock loss/restart.

The vendor `testclk_cnt_reg*` exception selector matches144 FDCE **and24 CARRY8**
cells (three carry cells per lane). Thus it includes combinational cells as
startpoints, explaining the eight `Invalid startpoint` warnings without implying
that all counter flops were absent. Do not silently replace these exceptions or
claim every selected path is suppressed; the fresh check_timing/CDC reports and
active-clock constraints remain the basis for acceptance. The data-hold protocol
above, rather than an exception alone, supplies the functional rationale.

Evidence: `evidence/pv-bank-swap-vendor-cdc` contains routed cell connections,
summary assertions, source/XDC identities, Vivado log and unchanged DCP hash.
No vendor source, constraints or checkpoint was changed. This closes the chain
attribute and declared-clock questions; reset release and remaining exception
coverage still need their stated acceptance scopes recorded before signoff.

## Generated ResetWrangler digital regression

The exact six generated modules in PFSulk pass a new independent-clock test:
6 release episodes,901090 checks, terminal exit0. It exercises each of three
reset sources, interruption halfway through debounce, overlapping causes,
asynchronous assertion without clock advancement, and one stopped destination.
Running domains release after debounce; the stopped destination remains reset
until its own three rising edges after restart. Source hashes independently pass.
Reproduce with `bash prototypes/standard_attention/run_generated_reset_wrangler.sh
/absolute/path/to/design/rtl` (one shell command). Evidence is
`evidence/pv-bank-swap-reset-wrangler`.

This validates the intended digital startup contract behind the28 counter-reset
rows and two deglitch rows; it does not simulate metastability or vendor PCIe/HBM
retraining, nor authorize reset with outstanding DMA. Those limits remain explicit.

## Remaining exceptions and experimental-export scope

The current exceptions report has eight Invalid-startpoint rows, all from the
vendor counter selector discussed above. Its ten Non-existent-path rows are
clock-group entries (positions92–97), involving xdma_ref_clk or pipe_clk and
vendor GT TXOUTCLK/intclk; they are not missing FSA register startpoints. A
non-existent timed path is not itself an active unconstrained path. Active-path
coverage is checked separately in check_timing, whose remaining endpoints are
the30 unused HBM READY pins and the asynchronous prst_n input already inspected.
No timing exception was added to suppress an FSA path.

The routed timing/route/DRC and source/netlist inspections support producing an
**experimental image for controlled bring-up**. This does not close production
CDC, clock-loss/retrain or error recovery acceptance. Export may run while the
last Qwen replay is pending; its artifact must retain that pending qualification
and must not be presented as a release-approved or board-tested image. No board
programming is performed by export. Model/board acceptance still requires the
new ABI image to be manually loaded and the device/workspace identified.

## Bus-skew reporting follow-up

Experimental export repeats Vivado's reminder that explicit bus-skew constraints
exist. The standard implementation template omitted `report_bus_skew`, although
the legacy ICT implementation includes it. This is a report-coverage gap: the
existing setup/hold/pulse pass does not prove those separate skew constraints.
The template now emits `audit/bus_skew.txt` on future implementations. A read-only
`inspect_bus_skew.tcl` run is pending on the current routed DCP, with output
`/tmp/fsa-standard-bank-swap-bus-skew01`. No RTL, checkpoint or constraint changed.
Experimental image generation may continue, but do not mark skew acceptance or
full physical acceptance passed until that report is inspected.

### Bus-skew completion and experimental image

The read-only current-DCP bus-skew inspection exits0. All14 summary rows meet
their constraints; minimum slack is+2.989ns (4ns requirement,1.011ns actual).
The other pointer/handshake constraints also pass. No VIOLATED path is reported.
The original routed checkpoint SHA256 remains unchanged.

Experimental bitgen also exits0 after repeated setup/hold/pulse, route and DRC
reports; write_bitstream reports zero errors and zero critical warnings. Image:
`/tmp/fsa-standard-bank-swap-experimental01/STANDARD-ATTENTION-A150-APB100_EXPERIMENTAL.bit`.
SHA256: `91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43`.
Evidence: `evidence/pv-bank-swap-bitstream-export`.
The artifact manifest retains pending Qwen qualification at launch, unclosed
production reset/retrain assumptions and no board test/release approval. This
is a real exported image, not evidence of a loaded board or FPGA model inference.
