# Score output register candidate

## Observed board path

Read-only diagnosis of PV-FTZ predecessor `G3vGhc` post-place checkpoint exits 0
with checkpoint SHA256 unchanged. Setup WNS -1.204 ns / TNS -22535.578 ns,
66835 failures; hold -2.328 ns / 7660 failures; pulse slack 0 / no failures.
These are placement estimates, not final routed timing. Evidence:
`evidence/ftz-postplace-diagnosis`.

Worst path: `.../scores/scores/finalize/emit_index_reg[0]_rep/C` to
`.../scores/online/index_reg[3]_rep__6/D`, 7.574 ns (logic 0.579, route
6.995 ns = 92.355%), eight logic levels (LUT4=1, LUT5=1, LUT6=5, RAMD32=1).
Source inspection connects this to `scores[emit_index]`/`keeps[emit_index]`
asynchronous selection followed by online input validation and index update.
The routing-dominated selection/validation path differs from the earlier
normalization arithmetic-to-publication path; placement of independent global
runs changes which one is worst. Final physical benefit remains unproven.

## Candidate and cost

On top of the normalization-publication/PV-FTZ candidate, `score_finalize` adds
a PREFETCH state and registered 512-bit payload plus 16-bit mask. The final
COMMIT is followed by PREFETCH so the last stored beat is visible before read.
PREFETCH reads the selected memory entry unconditionally; EMIT holds payload,
mask and index stable until handshake. After each non-final handshake the
index advances and one new PREFETCH cycle is inserted. Final handshake still
marks tile completion. Payload registers are not reset; state owns validity
and prevents stale output publication after reset.

This adds one loading cycle per emitted beat (16 per tile), independent of
backpressure. It preserves PE depth, arithmetic order, masks, maxima and
interface values. It is a timing experiment, not an accepted speedup or
bitstream. Unit tests add reset/restart while loading after beats 0, 7 and 14;
existing random backpressure/data stability and arithmetic/reset tests remain.
A new package is being built at `/tmp/fsa-package-score-prefetch-01`.
All older model/physical runs use frozen packages and are retained unchanged.
Unit, integrated numerical and physical acceptance of this candidate are pending.

## Unit acceptance

`/tmp/fsa-score-finalize.hkAtms` exits 0 and verifies input hashes: 175 tiles,
44800 scaled words, 64976 maxima checks, 15 rejected transactions, 26982 cycles.
All 80 arithmetic-boundary resets and three new output-loading reset/restarts
pass, along with existing stall stability checks. Evidence: `evidence/score-prefetch-unit`.
Integrated/model/physical acceptance remains pending; no PE stages changed.

## Integrated acceptance and physical run

Package `/tmp/fsa-package-score-prefetch-01` passes generation/lint with 57 modules;
bundle SHA256 `2ada09125a53a183a9ddd976d5e56ce4054b6faf586092fb80a24bcd276514bb`.
Whole-core `/tmp/fsa-packaged-attention.KveS80` exits 0: 29 tiles, 17 final jobs,
6 rejects, 225272 cycles (previous publication fixture 224474), unchanged mixed
error 2.57985208e-5 and absolute error 2.59773347e-5. Memory counts remain
AR512/R7200/AW137/W1888/B137; AXI-Lite reads become 30551. The fixture cycle
change includes polling/backpressure effects; it is not an end-to-end benchmark.

Original DeepSeek case 672 at `/tmp/fsa-deepseek-captured-attention.8MSqZS` exits
0 with mixed error 2.66367657e-12 and 15271 cycles (previous publication candidate
15264). Both runs verify source hashes and independent first-tile Python FP64
references. Evidence: `score-prefetch-integrated` and `score-prefetch-case672`.

Elaboration `/tmp/fsa-nm37-attention-elaboration.oQj1lV` exits 0 with verified
hashes and structural audit: legacy RTL unchanged apart from ordering, one
16x16 standard array, control address32/memory256/address34/localID2. Evidence:
`score-prefetch-elaboration`. Generated startup regression is running; full
physical implementation is `/tmp/fsa-nm37-standard-implementation.yODsPs`.
No new image or timing improvement is accepted yet. Full model schedules and
long-context coverage for this exact package remain required.

## Generated startup acceptance and complete replay launches

Generated NM37 startup `/tmp/fsa-nm37-startup-path.2c43eU` passes with
verified source hashes: independently phased 150:100 clocks, 119 blocked-before-
completion checks, 29 tiles / 17 final jobs / 5 rejects, 227502 cycles.
Mixed error is 2.57985208e-5 and absolute error 2.59773347e-5. Concurrent
synthetic XDMA reads/writes complete 84831/55586 transactions; simultaneous
AR/AW demand occurs for 550/551 cycles. This is digital simulation, not vendor
CDC signoff or a programmed FPGA test. Evidence: `evidence/score-prefetch-startup`.

This exact package now has independent long-context regression running at
`/tmp/fsa-long-attention.PjmDDm`, complete Qwen 1792-case replay at
`/tmp/fsa-captured-attention.GbYy1U`, and complete DeepSeek 1344-case replay at
`/tmp/fsa-deepseek-captured-attention.1hzCLm`. These remain pending; no older
package's pass is substituted. Whole-board implementation remains in progress.

## Reset constraint follow-up (not waived)

The preserved all-arithmetic routed report contains CDC-8 on
`wrangler/nodeOut_reset_catcher_2/io_sync_reset_chain/output_chain/sync_2_reg/CLR`.
Generated `AsyncResetSynchronizerPrimitiveShiftReg_d3_i0.sv` shows three
asynchronously reset registers shifting a constant one, with output `sync_0`,
and no explicit ASYNC_REG attribute. Generated source alone does not establish
implemented properties or placement. A separate read-only implemented-netlist
inspection is running at `/tmp/fsa-reset-chain-audit01`, using
`prototypes/standard_attention/inspect_reset_chain.tcl` against the preserved
`NRHb7C` routed checkpoint. It enumerates all three cells, attributes and pin/net
connections and re-reports CDC. No constraint is relaxed or checkpoint changed;
this pending diagnosis is not CDC acceptance and does not alter live builds.

## Long-context acceptance

`/tmp/fsa-long-attention.PjmDDm` exits 0 with all recorded input hashes verified.
It completes two causal d128 tasks over 1024 KV tokens: one prefill-tail query
block and one-token decode, 128 tiles and two final writes, with no reset between
tasks. Mixed and absolute error are both 4.90143848e-7. The fixture takes
1799496 cycles versus 1797823 for the normalization-publication predecessor;
this includes register-loading and polling effects, not an end-to-end speedup.
Evidence: `evidence/score-prefetch-long-context`. Complete real-model input
replays and physical acceptance remain pending; this is simulated RTL.

## Synthesis result (not routed acceptance)

Frozen yODsPs score-prefetch implementation has completed synthesis and entered
optimization. Whole-board LUT=413902 (logic403111, LUTRAM10106, SRL685),
FF=265569, DSP=514, RAMB36=60. Relative to normalization-publication NBJ5Ux
synthesis, this is +35 LUT and +553 FF with unchanged memory/DSP counts.
The current PV-prefetch RTL is not included in this frozen result.

Setup WNS=+0.303 ns, TNS=0, zero failures; hold WHS=-0.891 ns,
THS=-12888.260 ns, 290450 failures; pulse worst=-0.102 ns, total=-0.620 ns,
eight failures. The summary therefore fails overall; synthesis setup alone
is not acceptance. Evidence: `evidence/score-prefetch-synthesis`. Full route,
constraints, CDC and DRC remain required.

## Complete DeepSeek replay accepted

`/tmp/fsa-deepseek-captured-attention.1hzCLm` exits0. Selection and ordered
completion indices are exactly0..1343 from the original pinned DeepSeek capture;
all source/tensor hashes pass independently after termination. The reused C++
log label says Qwen, but selection provenance identifies DeepSeek (not a second
Qwen claim). Results:1344 tiles/jobs,20423986 cycles, mixed1.97532387e-5,
absolute2.83503328e-5. Independent first-tile FP64 check passes (2048 values).
This is captured-input replay, not model-wide closed-loop FPGA inference.
Evidence: `evidence/score-prefetch-deepseek-all`. Qwen and physical runs remain
pending; current source's newer PV-prefetch needs its own completed replay.

## Score-only post-place diagnosis

Read-only diagnostic of `yODsPs/post_place.dcp` exits0, with checkpoint SHA256
unchanged. WNS−1.144/TNS−15058.289ns,46653 setup failures; WHS−1.140ns,
6305 hold failures. Pulse checks have no failures. These are placement estimates,
not final routed acceptance, and this run precedes the reset annotation fix.

Worst path is HBM interface0 `AWREADY_PIPE` → crossbar AW arbitration → writer
`aw_fire` / `last_seen` logic → descriptor-valid/control →
`saved_query_end_reg[5]/CE`. Delay7.535ns=logic0.902+route6.633ns (88.029%),
eight LUT levels; final enable net fanout468. The reported source pin ACLK
identifies the HBM clock-to-output arc, **not a clock mistakenly used as data**.

This is a cross-interface ready/control chain distinct from the PV history
publication path in the predecessor's final routed report. It suggests reviewing
registered task acceptance or AXI-channel buffering if the current final routed
candidate confirms the same issue. Do not insert an arbitrary delay into AXI
ready/valid: preserve independent AW/W ordering, backpressure, fault isolation,
reset and response completion. No RTL change is justified solely by this
placement estimate. Evidence: `evidence/score-postplace-diagnosis`.

## Source audit of the HBM-ready chain

`attention_write_id_guard.sv` computes `owned` from registered AW/WLAST state
**or the current-cycle handshakes**. `fault_now` classifies a handshaken B response
against that ownership. `guarded_mmio_attention.sv` includes it in aggregate
error, which suppresses descriptor issue through the nested control/router.
Consequently AWREADY can reach descriptor-register enables even though neither
the descriptor nor the compute arithmetic consumes AWREADY as data.

The ownership check deliberately permits a response coincident with completion
of AW/WLAST and rejects a stray or wrong-ID response. Removing current-cycle
terms without buffering would falsely reject supported handshakes. Registering
only the error without controlling new descriptors could instead start work
before the fault becomes visible. Forward AW/W offers must remain irrevocable
and outstanding work must drain after a fault.

If the current candidate confirms this path, first evaluate a conservative
new-descriptor pause while an external B response is present (independent of
AWREADY), or a fully registered B/ownership check with delayed task admission.
The former may expose a simpler gating expression without touching the data
channels; the latter needs response storage and backpressure accounting. Neither
is implemented or claimed equivalent yet. Required directed coverage includes
AW-before-W, W-before-AW, AW/WLAST/B coincidence, stray/wrong-ID B simultaneous
with descriptor offer, response stalls, and reset with documented bus quiescence.

## Completed Qwen full replay

The score-prefetch run `GbYy1U` terminated with exit 0. All 1792 original
case indices completed exactly once in order, totaling 27209324 cycles.
Maximum mixed error is 5.75202911e-5; maximum absolute error is
1.14830723e-4. Frozen source/capture hashes were independently rechecked.
An independent first-tile FP64 check passed for 2048 values with maximum
absolute/mixed error 8.4908885963908e-7.

Both full model capture sets are now accepted for this score-only candidate.
This does not accept the newer PV bank-swap candidate, whose full replays
remain running, or demonstrate closed-loop FPGA model execution.
Evidence: `evidence/score-prefetch-qwen-all`.
