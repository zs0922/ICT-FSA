# PV history bank swap candidate

## Evidence motivating the experiment

PV-FTZ's final routed path runs from normalization error gating into thousands
of PV history copy enables (WNS−2.425ns,87.471% route delay). Its SLR report
also shows SLR0 CLB sites97.41% occupied while CLB LUTs use47.89%; register use
is24.27%. Whole-device LUT totals alone therefore hide packing pressure.
Current PV-prefetch placement also warns of high congestion. These observations
do not prove a specific new layout will meet timing, but justify eliminating
the same retained whole-tile copy from the current design.

Source change: replace history/shadow arrays with two role-switched128×512-bit
banks. Arithmetic reads the committed bank; completed feature results write
only the other bank. Output PREFETCH reads that work bank. On the accepted final
output beat, swap the bank-selection bit and commit metadata. No parallel
65536-bit payload copy remains. Until that handshake the old bank stays active.

Reset clears validity/selection, not payload. Fresh tasks bypass invalid history
and overwrite every feature before publication. Smaller dimensions may leave
unused tail entries; dimension/context validation prevents reading those entries
as history. Arithmetic operation order, signed-result FTZ, output PREFETCH,
PE stages, interface handshakes and cycle schedule are unchanged. No BRAM
inference or timing/resource reduction is claimed until synthesis checks it.

## Initial acceptance

Unit `H6fAeo` exits0 with unchanged190tiles/65792words/6170stallchecks/25rejects/
121resets/385086cycles. Includes repeated history recurrence across bank swaps,
fresh contexts, dimensions16/64/128, zero-alpha/masked rows,85 arithmetic-phase
reset/restarts and3 output-prefetch reset/restarts. All source hashes pass.
Evidence: `evidence/pv-bank-swap-unit`.

Package exits0 with57 modules, lint and source hashes verified; bundle SHA256
`f91a08048b77b3cb80e990ae33dea1c6dc8cbb936591f8a363c4fb45f30b2e49`.
Evidence: `evidence/pv-bank-swap-package`.

In progress: whole core,1024-KV two-task regression and board elaboration, with
launch logs `/tmp/fsa-pv-bank-swap-{core,long,elaboration}01-launch.log`.
Isolated old/new PV synthesis uses identical arithmetic RTL/tool/part/boundary
in `/tmp/fsa-pv-bank-memory-{old,new}01`; results are pending. This compares
standalone synthesis only, not board resource/timing acceptance. Older physical
runs and model replays remain frozen and are not counted for this changed RTL.

## Whole core and elaboration accepted; physical run launched

Whole-core `MdzAnT` exits0 with verified source hashes:29tiles,17finaljobs,
6rejects,226196cycles, mixed2.57985208e-5/absolute2.59773347e-5. Counters match
PV-prefetch:AR512/R7200/AW137/W1888/B137, AXILreads30683. Independent FP64
first-tile mixed2.4721220255208287e-5 passes. Evidence:`pv-bank-swap-core`.

Elaboration `bQceQh` exits0 with verified hashes and structural audit: legacy
unchanged except ordering; one16×16 standard array, control32 and
memory256/address34/localID2. Evidence:`pv-bank-swap-elaboration`.

Full implementation is newly launched at
`/tmp/fsa-nm37-standard-implementation.PFSulk`, frozen-driver record
`/tmp/fsa-frozen-implementation-launch.bghpquf5`. This is pending, not a timing
pass. Startup and long-context regressions are running. Complete Qwen/DeepSeek
replays have separate launches `/tmp/fsa-pv-bank-swap-{qwen,deepseek}01-launch.log`;
no earlier package's model replay is substituted. No bitstream is exported.

## Matched isolated synthesis comparison

Both old/new measurements exit0; their frozen input hashes pass after completion.
Same generated PVArithmetic, part, Vivado version and standalone PV boundary:

| Synthesis resource | Copy-based PV | Bank-swap PV | Change |
|---|---:|---:|---:|
| Total LUT | 53854 | 24288 | -29566 |
| Logic LUT | 53542 | 19880 | -33662 |
| LUT as memory | 312 | 4408 | +4096 |
| FF | 139703 | 8889 | -130814 |
| DSP | 32 | 32 | 0 |
| BRAM tile | 0 | 0 | 0 |

Removing the all-entry copy lets both payload banks use distributed memory,
instead of large register arrays. It does **not** infer BRAM in this experiment.
This is direct synthesis evidence, not a predicted whole-board subtraction:
physical optimization, packing and cross-boundary optimization can change the
final numbers. No Fmax conclusion follows from this resource-only OOC run.
Evidence: `evidence/pv-bank-swap-synthesis` includes both source variants, tool
logs, primitive counts, utilization and frozen-input hashes. Whole-board
`PFSulk` and all integration/model gates remain independently required.

## Generated startup accepted

`VexeIU` exits0 with all source hashes verified. Independently phased150:100
clocks pass119 blocked-before-completion checks. Generated control/core/HBM
startup fixture completes29tiles/17finaljobs/5rejects in228672cycles; mixed
error2.57985208e-5, absolute2.59773347e-5, unchanged from PV-prefetch. Concurrent
synthetic XDMA traffic completes85271reads/55892writes with541/546 cycles of
simultaneous AR/AW demand. Evidence:`evidence/pv-bank-swap-startup`. This digital
startup regression does not certify analog CDC or routed timing. Long-context,
full model captures and whole-board implementation are still pending.

## Long-context acceptance

`Kxu36Z` exits0 with all input hashes independently verified. Exact ordered
KV block indices0..63 complete for prefill-tail, then0..63 for single-query
decode with no reset between tasks. Total128tiles/two final writes, mixed and
absolute error4.90143848e-7,1815701cycles: identical to PV-prefetch before the
bank-swap change. Evidence:`evidence/pv-bank-swap-long-context`. The per-tile C++
oracle checks each step; exported first-tile metadata must not be paired with
final-task output in the single-tile Python checker. This does not represent
full1024-query prefill or model inference on a board.

The subsequent read-only PV-prefetch placement diagnosis further localizes
packing pressure: SLR0 CLB95.92% vs LUT47.90%, and PV accounts for49% of cells
listed in the reported global level5 congestion window. See
[prefetch diagnosis](pv-prefetch-review.md#post-place-timing-and-congestion-diagnosis).
This supports the storage-compaction experiment; it does not replace the new
candidate's physical acceptance or prove all remaining critical paths disappear.

## Whole-board synthesis comparison

Both frozen input manifests were independently rechecked after the current
run produced its post-synthesis reports. Same NM37 part, Vivado version and
report stage; predecessor `1Itlur` versus bank-swap `PFSulk`:

| Resource | PV-prefetch | Bank-swap | Change |
|---|---:|---:|---:|
| Total LUT | 413962 | 384711 | -29251 |
| Logic LUT | 403171 | 369824 | -33347 |
| LUTRAM | 10106 | 14202 | +4096 |
| SRL | 685 | 685 | 0 |
| FF | 266120 | 134995 | -131125 |
| RAMB36 | 60 | 60 | 0 |
| DSP | 514 | 514 | 0 |

This confirms resource reduction at the whole-board synthesis boundary, distinct
from the standalone PV experiment. It does not establish placement density,
routed resource counts or Fmax. The current synthesis timing summary has
WNS+0.303ns and zero setup failures, but WHS-0.891ns (190786 hold failures)
and WPWS-0.102ns (8 pulse failures). Therefore its summary is **not a pass**.
Placement/routing and final CDC/constraint/DRC reviews remain required.

Evidence: `evidence/pv-bank-swap-board-synthesis` contains both frozen input
manifests, tool versions, full utilization/timing reports, parsed comparison
and artifact hashes. The implementation process remains running; this records
a completed intermediate report stage, not successful process termination.

## Post-placement diagnostic

Read-only diagnostic exits0 and the original `PFSulk/post_place.dcp` SHA256
is unchanged. Compared with PV-prefetch's placed SLR0 CLB95.92%, this candidate
uses60.04% (33000 sites); SLR1 uses57.53%, SLR2 uses3.53%. The placement
congestion report says no congestion windows are found above level5. This is
not a guarantee that routing has no congestion.

Global maximum-delay summary WNS+0.166ns/TNS0 with no setup failures. The worst
reported path is **recovery**, from `pcieResetControl/released_reg/C` to
PCIe `as_mac_in_detect_ff1_reg/PRE`; requirement2.000ns, data0.591ns
(logic0.170,route0.421), two LUT levels, skew-0.923ns. Do not describe this
as the FSA arithmetic critical path.

Hold remains failing: WHS-1.038ns/THS-725.067ns,5084 failing endpoints.
Pulse checks have no violations. Thus the full timing summary is not accepted.
Route-stage hold repair and final setup/hold/pulse/CDC/constraints/DRC checks
remain outstanding; no bitstream is exported.

Evidence: `evidence/pv-bank-swap-postplace-diagnosis`, including complete reports,
read-only Tcl, Vivado log and pre/post-verified checkpoint hash.

## Completed routed timing pass (CDC/constraints pending)

`PFSulk` and its frozen launcher terminate with exit0; all frozen input hashes
pass independent post-run verification. Final WNS+0.012ns/TNS0, WHS+0.010ns/THS0,
WPWS0/TPWS0: all setup, hold and pulse failure counts are zero. All541942
routable nets are fully routed with zero routing errors. DUT/APB periods pass
the explicit150MHz/100MHz checks.

The global worst maximum-delay path is **recovery**, from
`wrangler/deglitched_deglitch/reg_0_reg/C` to
`wrangler/nodeOut_reset_catcher/io_sync_reset_chain/output_chain/sync_0_reg_rep_replica_6/CLR`.
Data3.670ns=logic0.078+route3.592ns (97.875%), no LUT levels, skew+0.617ns,
requirement3.333ns. This is reset release, not FSA arithmetic Fmax.

Final resources: totalLUT380924,logicLUT367202,LUTRAM13260,SRL462,
FF133849,DSP514,RAMB36=60. DRC has1743 findings:818/385/514 DSP pipeline
warnings, one BUFG cascade warning, one no-routable-load warning,24 advisories;
no Error/Critical severity in that summary. CDC still reports7 CDC-7,2 CDC-10,
16 CDC-11 Critical and172 CDC-15 Warning findings. These require review; they
are not waived by positive timing or the absence of DRC errors.

Evidence: `evidence/pv-bank-swap-routed-timing`. HBM endpoint and reset-netlist
read-only checks are running on this exact final checkpoint. Full captured-model
replays remain independently pending. No bitstream export or board/model
execution is claimed at this checkpoint.

## Current bank-swap DeepSeek complete replay

The current package completed all 1344 captured DeepSeek input cases in exact
selection order (terminal exit 0), with 20424294 cycles, maximum mixed error
1.97532387e-5 and absolute error 2.83503328e-5. Frozen source hashes independently
pass. An independent FP64 first-tile check passes (2048 values; mixed
4.888710746914215e-7, absolute 6.148860318688776e-7). Results and cycles match
the preceding PV-prefetch candidate. Evidence: `evidence/pv-bank-swap-deepseek-all`.
This is captured-input RTL replay, not FPGA execution or a closed-loop model run.

## Current bank-swap Qwen complete replay

All1792 cases complete in exact order with terminal exit0 and independently
verified frozen hashes. Results:27211074 cycles, maximum mixed error5.75202911e-5,
absolute1.14830723e-4. The independent FP64 first-tile comparison passes across
2048 values (absolute/mixed8.4908885963908e-7). Evidence:
`evidence/pv-bank-swap-qwen-all`. This matches the PV-prefetch predecessor's
cycles and errors. Together with the1344-case DeepSeek replay, both captured
model input schedules now pass for the current bank-swap package. They still
are not closed-loop FPGA inference or board performance evidence.
