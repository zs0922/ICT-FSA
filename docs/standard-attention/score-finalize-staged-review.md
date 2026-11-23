# Score finalization pipeline

The constrained synthesis diagnostic identifies a -3.015ns setup path at
6.667ns: scale register through FP32 multiplication and maximum comparison to
maxima enable (9.396ns, 41 logic levels). This change registers accepted score
operands, uses two internal FMA stages, captures scaled scores, then validates
and updates the tile maximum in a separate commit cycle. The sequence requires
five clocks per accepted key beat instead of one; upstream backpressure is
explicit. Head scale, absolute causal/padding masks, numeric-domain screening
and all sixteen-beat tile publication semantics are preserved.

The captured key index stays fixed until commit, so its keep mask remains
aligned. Invalid incoming values/indices fail immediately; invalid computed
values fail at commit. No tile is published until the last beat commits. Reset
returns to idle and abandons intermediate arithmetic; intermediate payload is
overwritten before the next publication. The integrated ScoreScaleFMA clock is
now connected explicitly; its unused reset remains pruned.

Standalone test `/tmp/fsa-score-finalize.nKpPrq` passes 172 tiles, 44032 output
words, 65216 maximum checks, 15 rejected transactions and 80 new reset/restart
boundaries covering operand/FMA/result/commit ages across all sixteen beats.
Independent host FP32 fma, exact masks/maxima, signed-zero and finite exponent
boundary checks remain unchanged. Direct feed fixtures now honor in_ready
instead of assuming a one-cycle input cadence. Final exit is zero with source
hash verification. Evidence: `evidence/score-finalize-staged`.

The integrated candidate also enables two-stage reciprocal and final
normalization products. All integrated compile entries that instantiate
ControllerAttentionParts now set `FSA_NORMALIZE_PRODUCT_PIPELINE`, matching the
explicit `NormalizeArithmetic` stage parameters; standalone optional/default
configuration is unchanged. Package generation is running at
`/tmp/fsa-package-all-arithmetic-staged-01`. Whole-core, real captured inputs,
board elaboration and full timing validation remain required. The normalization
2/2 isolated route is still pending, so no 150MHz closure claim is made.

## Combined arithmetic pipeline regression accepted, physical run active

Package `all-arithmetic-staged-01` generation/lint passes, bundle SHA256
`69f22db7cc836022675a2ea7b1234e100a95ce1af09cbb941701472781e21ae5`.
Whole-core AXI regression `/tmp/fsa-packaged-attention.w1KKU5` passes 29 tiles,
17 final jobs, six rejects; maximum true-exp mixed error 2.57985208e-5 remains
unchanged. The fixture uses 220344 cycles (209648 with only softmax/PV internal
staging). Independent Python FP64 reference also passes for its exported first
tile. Board elaboration `/tmp/fsa-nm37-attention-elaboration.rmoknm` and structural
review pass: default legacy unchanged apart from ordering, one 16x16 standard
array, control/memory widths unchanged. Evidence: `evidence/all-arithmetic-integrated`.

A fresh complete implementation is active at
`/tmp/fsa-nm37-standard-implementation.NRHb7C`. Selected real-Qwen 28-head replay
is active at `/tmp/fsa-captured-attention.iXwTml`. Frozen earlier implementations
and the PV-only 1792-case replay remain intact and active. No new complete-design
timing pass or bitstream has been established; no board programming is performed.

Selected 28 real-Qwen layer/head inputs now pass for the combined candidate at
`/tmp/fsa-captured-attention.iXwTml`: max mixed error 3.38893771e-5, max absolute
error 1.14830723e-4, unchanged from earlier selected-head results. The fixture
uses 416901 simulation cycles; this is not FPGA latency. Independent Python
first-tile FP64/reference and arithmetic readback checks also pass. Evidence:
`evidence/all-arithmetic-qwen`. Full 1792-case all-head/prefill/decode replay of
this exact package is now active at `/tmp/fsa-captured-attention.dRl2Hm`.
Generated full-path/startup/concurrent-traffic regression is running separately
at `/tmp/fsa-nm37-startup-path.iq0tJO`, and two synthetic 1024-KV-token long-stream
tasks at `/tmp/fsa-long-attention.vqRwY8`. These are pending, not accepted results.

Generated startup/full-path regression now passes for this candidate, exit 0
with verified sources: 29 tiles, 17 final jobs, five rejects, 82913 competing
synthetic reads, 54328 competing synthetic writes, 119 blocked-before-startup
checks using independently phased 150:100 clocks. Mixed error remains
2.57985208e-5; fixture cycles 222345. Evidence: `evidence/all-arithmetic-startup`.
This covers generated digital control/memory/startup components and synthetic
traffic, not vendor PCIe/HBM PHY, analog CDC behavior or physical board acceptance.

## Combined whole-board synthesis: remaining QK accumulation path

The frozen `NRHb7C` candidate completed synthesis. Evidence with hashes is in
`evidence/all-arithmetic-synthesis`. WNS improves from -4.803ns for PV-only
internal staging to -2.496ns; setup failing endpoints fall from 7040 to 672.
This is not a routed timing pass. WHS is -0.891ns and pulse-width slack -0.102ns.

Resources change from 430063 to 425616 total LUT, 236524 to 272069 FF, 514 to
482 DSP, with 60 RAMB36 unchanged. These are synthesis counts, not final placed
resources or measured throughput.

The worst path is capture bank 12 `index_reg[0]` to lane 12 `held_reg[0]/R`:
8.864ns, 44 logic levels, 2.683ns logic / 6.181ns estimated routing. Its logical
source is the indexed partial-score memory feeding the FP32 FMA(a,1,b) in
`GenerateControllerScore.scala`, with immediate result capture in
`controller_score_capture.sv`. The destination /R alone must not be interpreted
as a board reset-distribution problem: synthesis can implement arithmetic result
selection with a register synchronous-reset pin. The next repair should register
operands and use internal adder stages with valid/response alignment, preserving
one outstanding add per lane and reset cancellation. Current full implementation
and captured replay remain frozen and continue; no new image is accepted.

## Final routed failure of all-arithmetic/pre-QK-staging candidate

Frozen implementation `/tmp/fsa-nm37-standard-implementation.NRHb7C` completes
routing and post-route optimization, writes `post_route.dcp` and reports, then
exits 1 at the explicit global setup timing gate. The launcher verifies all
frozen implementation inputs unchanged. This candidate precedes QK accumulator
staging, PV FTZ and normalization publication; it does not certify those later
packages and cannot be exported as an accepted image.

Final setup WNS **-4.076 ns**, TNS **-179427.250 ns**, 148102 failing endpoints.
Hold WHS +0.002 ns / THS 0, pulse slack 0 / total violation 0. Worst setup is
`.../scores/scores/capture/capture/banks[4].bank/index_reg[0]/C` to
`.../scores/scores/capture/arithmetic[4].held_reg[29]/D`, at 6.667 ns period.
Data delay 10.586 ns comprises logic 3.389 ns and route 7.197 ns (67.986%);
42 levels include CARRY8=16 and RAMS32=1. This confirms the QK accumulation
selection/arithmetic chain needed a timing cut, consistent with the later QK
pipeline work. It is not a reset-distribution worst path.

Routed resources: LUT 417097 (logic 407473, LUTRAM 9162, SRL 462), FF 271197,
DSP 482, RAMB36 60. Evidence: `evidence/all-arithmetic-routed-failure`.
Additional read-only route/DRC/constraint/CDC reporting is running at
`/tmp/fsa-all-arithmetic-routed-audit02`; no constraints or checkpoint are changed.
The first read-only report attempt failed before opening a checkpoint because
a relative Tcl path was used from `/tmp`; its log is retained at
`/tmp/fsa-all-arithmetic-routed-audit01.log`. The retry uses the absolute script
path and a new result directory. No bitstream is exported.

## Read-only routed audit completed

`/tmp/fsa-all-arithmetic-routed-audit02` exits 0 after report generation; the
checkpoint SHA256 is unchanged. This exit code means reports were generated,
not that timing passed. The independent timing parser confirms `failures=[wns]`,
`timing_summary_pass=false`, `full_physical_acceptance=false`.

* Route: all 682673 routable nets fully routed, zero routing errors.
* Expected 150 MHz DUT / 100 MHz APB clocks are present.
* DRC: no Error/Critical rows; 794 DPIP-2, 369 DPOP-3, 482 DPOP-4 warnings,
  one REQP-1852 cascaded HBM reference clock-buffer warning and one RTSTAT-10
  no-routable-load warning. 24 advisories comprise CIVCHK-3/4 and 22 RAM
  write-first collision advisories. These are findings, not blanket waivers.
* CDC: CDC-7 critical 7, CDC-10 critical 2, CDC-11 critical 16; CDC-8 warning 1,
  CDC-15 warning 172. The critical rows concern PCIe/reset circuitry and PCIe
  PHY fanout. CDC-8 identifies the wrangler deglitch output to reset-catcher
  chain with a missing ASYNC_REG property. Source/netlist review remains needed.
* `check_timing`: no missing clocks or combinational loops; 30 constant-clock
  HBM BREADY/RREADY endpoints (ports 1–15), and input `prst_n` without input
  delay. These require endpoint-specific justification, not a global false path.
* Exceptions include vendor CPLL-calibration invalid startpoints. No exceptions
  were added/relaxed during reporting; their original report is preserved.

Evidence: `evidence/all-arithmetic-routed-audit`. This historical candidate
remains rejected for setup timing. Later candidates need their own physical
reports and reset/CDC review; an old-IP label alone does not close a finding.
