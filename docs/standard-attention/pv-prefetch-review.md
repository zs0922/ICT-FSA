# Register PV output before normalization validation

Read-only post-place diagnosis of normalization-publication candidate NBJ5Ux
exits 0 and leaves its checkpoint hash unchanged. WNS=-0.850 ns,
TNS=-7680.716 ns (28665 setup failures); WHS=-0.903 ns (6815 hold failures).
This is a placed checkpoint, not final routed acceptance. Evidence:
`evidence/normalize-postplace-diagnosis`.

Worst path: PV emit_index[3] replicated register -> normalization lane 6
rawFMA DSP CEB2. Data delay 7.403 ns = logic 0.715 + route 6.688 ns
(90.342% route), nine levels including MUXF7/MUXF8. PV originally reads
`shadow[emit_index]` combinationally into normalization validation/control.

Candidate adds PREFETCH to PV: capture one 512-bit shadow entry, then EMIT
holds the payload and index under backpressure. After a non-final handshake,
increment index and return to PREFETCH. History still commits only on the
final output handshake. Payload has no reset; state prevents stale publication.
Adds one loading cycle per feature (16/64/128 per tile), without changing PE
or arithmetic stages, operation order, FTZ or input rejection. It is a timing
experiment, not a measured speedup.

Three tests reset/restart immediately after output beats 0, 7, 14, while the
next output loads; existing recurrence, fresh/history, stalled-output and
arithmetic reset tests remain. Unit run `/tmp/fsa-pv-accumulate.99mxUr` and
new package `/tmp/fsa-package-pv-prefetch-01` are pending. Older live packages
remain frozen. Integrated, long-context, real-input and physical acceptance
are required for this exact candidate before it can replace prior results.

## Unit acceptance

The unit process exits 0 and verifies its source hashes: 190 tiles, 65792
output words, 6170 stalled checks, 25 rejected cases, 121 resets, 385086 cycles.
All 85 arithmetic phase abort/restarts and three new output-prefetch restart
cases pass. Evidence: `evidence/pv-prefetch-unit`. Package/integrated/physical
acceptance remains pending.

## Package accepted; integrated regressions launched

Package process exits 0: 57 modules, generation/lint/hash checks pass. Bundle
SHA256 `f0ae4ed08c49598a99a2bc82d08c7813c3aa95b8da98858427a8ce0000ed847c`.
Evidence: `evidence/pv-prefetch-package`. Independent running checks:

- Whole-core: `/tmp/fsa-packaged-attention.yRkCmi`.
- 1024-KV long-context: `/tmp/fsa-long-attention.Sip6q8`.
- Original DeepSeek case 672: `/tmp/fsa-deepseek-captured-attention.wfWM69`.
- NM37 elaboration: `/tmp/fsa-nm37-attention-elaboration.ZQUzWT`.

None is counted as a pass until terminal status and source hashes are checked.
The score-prefetch physical runs yODsPs and 9r4ob4 precede this PV cut; the latter
adds the independently checked reset synchronizer attributes, not this RTL.

## Integrated and elaboration acceptance

Whole-core yRkCmi exits 0 with verified hashes: 29 tiles, 17 final jobs, six
rejects, 226196 cycles (score-prefetch predecessor: 225272). Mixed error remains
2.57985208e-5, absolute 2.59773347e-5. Memory counts AR512/R7200/AW137/W1888/B137
remain unchanged; polling AXI-Lite reads are 30683. This is a simulation fixture,
not hardware or end-to-end performance. Independent first-tile FP64 check passes.
Original DeepSeek case 672 wfWM69 exits 0 with verified hashes, 15271 cycles,
mixed error 2.66367657e-12; independent FP64 mixed error 2.662280118581606e-12.

Elaboration ZQUzWT exits 0 with verified hashes and structural audit: legacy
unchanged except ordering; one 16x16 standard array; negotiated control32 and
memory256/address34/localID2. Evidence: `pv-prefetch-integrated`,
`pv-prefetch-case672`, `pv-prefetch-elaboration`. Generated startup and
long-context remain running. New full implementation has been launched from
this elaboration with the reset attribute fix; see
`/tmp/fsa-pv-prefetch-impl-launch01.log`. No new timing acceptance claimed.

## Generated startup acceptance and full-replay launches

Generated startup HDoc8y exits 0 with all source hashes verified. Independently
phased 150:100 clocks pass 119 blocked-before-completion checks. Full core
completes 29 tiles / 17 final jobs / five rejects, 228672 cycles, unchanged
mixed error 2.57985208e-5. Concurrent synthetic XDMA-side traffic completes
85271 reads and 55892 writes, with simultaneous AR/AW demand on 541/546 cycles.
This digital fixture does not establish analog CDC or physical timing acceptance.
Evidence: `evidence/pv-prefetch-startup`.

The same package now has complete Qwen 1792-case replay running at
`/tmp/fsa-captured-attention.JHqCp0` and DeepSeek 1344-case replay at
`/tmp/fsa-deepseek-captured-attention.2jQnX3`. Long-context remains Sip6q8 and
full implementation is `/tmp/fsa-nm37-standard-implementation.1Itlur`.
These are pending, not passes; no actual FPGA/model invocation has occurred.

## Long-context acceptance

Sip6q8 exits 0 with all source hashes verified, exactly 64 ordered KV blocks
for prefill-tail and 64 for one-token decode, no reset between the tasks.
It completes 128 tiles/two final writes at d128 and KV length1024; mixed and
absolute error remain 4.90143848e-7. Cycles increase from score-prefetch's
1799496 to 1815701 (+16205, approximately 0.90%). This is the expected tradeoff
of an output loading stage and fixture scheduling, not measured hardware
speedup. Physical Fmax and total request latency remain unaccepted.
Evidence: `evidence/pv-prefetch-long-context`. Complete captured-model replays
and physical implementation are still running. This is simulated RTL, not
FPGA model closed-loop inference.

## Whole-board synthesis (not routed acceptance)

1Itlur completes synthesis with zero errors/critical warnings and 1226 ordinary
warnings. Reset-chain guards and all three ASYNC_REG assignments pass on its
actual synthesized netlist; separate annotated checkpoint is saved.
LUT413962 (logic403171, LUTRAM10106, SRL685), FF266120, DSP514, RAMB36=60.
Compared with score-prefetch synthesis this is +60 LUT/+551 FF, no DSP/memory
change. This does not yet quantify post-route timing or resource benefit.

Setup WNS+0.303 ns/TNS0/zero failures; hold WHS-0.891 ns/THS-12895.108 ns/
291104 failures; pulse worst-0.102 ns/total-0.620 ns/eight failures. The complete
summary fails and is not an image acceptance. Evidence: `pv-prefetch-synthesis`.
Optimization/placement/routing remain running; no bitstream exported.

## Post-place timing and congestion diagnosis

Read-only `1Itlur/post_place.dcp` diagnosis exits0 and leaves its checkpoint
SHA256 unchanged. Setup WNS−0.770ns/TNS−6271.880ns,22602 failures; hold
WHS−1.537ns/5529 failures; pulse no failures. These are placement estimates,
not final routed acceptance. Evidence:`evidence/pv-prefetch-postplace-diagnosis`.

Worst path: online softmax lane7 difference FMA `adderOutAbs_reg[3]/C` to
`delta_reg[7][7]/D`,6.850ns=logic1.362+route5.488ns (80.117%),19levels including
four CARRY8. This is a different endpoint from the prior HBM-ready and history
copy paths; their relative ranking can change through placement/routing.

SLR0 uses95.92% of CLB sites but47.90% of CLB LUT capacity and24.43% of registers.
The placer congestion report identifies a West/global level5 window
`CLEL_R_X40Y123`–`CLEM_X55Y154`: PV accounts for49% of the listed window's cells,
online arithmetic lane12 for24%, lane14 for8%. These percentages describe that
reported window, not shares of total design area or proof of a unique cause.
The hierarchical SLR crossing rows overlap and must not be summed as independent
crossings. This evidence supports testing PV storage compaction before further
arithmetic cuts; only the newer bank-swap physical run can establish its actual
packing/routing benefit. The prefetch candidate's final routing remains pending.

## Completed DeepSeek full replay

`2jQnX3` terminated with exit 0. Selection and completion indices both equal
0..1343 exactly in order. All frozen source/capture hashes pass independent
post-run verification. Total20424294cycles; maximum mixed error1.97532387e-5,
absolute2.83503328e-5. Independent first-tile FP64 reference passes2048values
(mixed4.888710746914215e-7, absolute6.148860318688776e-7).

The generic test executable labels cases “Qwen”; the frozen selection manifest
identifies the actual DeepSeek capture set. This is RTL replay, not closed-loop
FPGA model inference, and applies to PV-prefetch rather than the later bank
swap. Evidence: `evidence/pv-prefetch-deepseek-all`.

## Completed Qwen full replay

`JHqCp0` exits0 with exact ordered indices0..1791,1792tiles/jobs and
27211074cycles. All frozen input hashes independently pass. Maximum mixed
error5.75202911e-5, absolute1.14830723e-4. Independent first-tile FP64
reference passes2048values at maximum absolute/mixed error8.4908885963908e-7.
Evidence: `evidence/pv-prefetch-qwen-all`.

Both complete capture sets now pass for PV-prefetch. These are captured-input
RTL replays, not FPGA model inference, and do not certify the later bank-swap
package. Its own full replays remain running separately.
