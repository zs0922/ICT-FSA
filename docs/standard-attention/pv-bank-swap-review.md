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
