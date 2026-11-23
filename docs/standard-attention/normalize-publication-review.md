# Normalization publication timing diagnosis

Read-only post-place diagnostic of the QK-staged, pre-PV-FTZ implementation
`/tmp/fsa-nm37-standard-implementation.aQe8OO/design/obj/post_place.dcp`:
report run `/tmp/fsa-qk-postplace-diagnosis01` exits 0; checkpoint SHA256 remains
unchanged. Original 150MHz/APB100 constraints were restored from the checkpoint,
not added or relaxed. This is **post-placement estimated routing**, not final
route acceptance or timing of the newer FTZ package.

Global setup WNS -1.346 ns / TNS -18783.422 ns / 54381 failing endpoints;
hold WHS -1.923 ns / 7628 failing endpoints; pulse-width worst slack 0.000 ns
with no failing pulse endpoints. These do not pass timing.

Worst setup starts at normalization lane 4 FMA
`norm/arithmetic/m_4/rawFMA/alignShiftAmt2_reg[7]/C` and ends at
`norm/out_bits_reg[352]/CE`. Data delay 7.742 ns = logic 1.737 ns + estimated
route 6.005 ns (77.564%); 23 levels (4 CARRY8, 19 LUTs). Netlist detail shows
FMA rounding/output feeding the combined result-validity logic, then publication
control. This is not a global reset-distribution path. The current normalization
PRODUCT phase checks all lanes and publishes output in the same edge, coupling
arithmetic, cross-lane error reduction and output enables.

Candidate repair: capture each lane's product and local error bit first, then
in a separate publication cycle reduce the held flags and expose held data.
Preserve arithmetic order, precision, underflow rejection for normalization,
valid/ready ownership, reset discard and PE stages. This adds one normalization
publication cycle per feature, not a relaxed timing constraint. Unit reset and
backpressure tests, whole-core/model regressions, isolated physical and fresh
full-board timing must evaluate it before claiming benefit.

Evidence: `evidence/qk-postplace-diagnosis` contains the report command,
checkpoint hash and compressed clocks/timing/top30 paths. Existing full-route
jobs remain unchanged and their eventual results must still be reviewed.

## Candidate unit acceptance

Pipeline mode now captures each product and its local fault bit at the previous
publication edge; a new PUBLISH state checks the held flags and publishes held
data one cycle later. Arithmetic stages, rounding, normalization underflow
rejection, input validation and the non-pipelined reference path are unchanged.
The state owns the payload, so reset discards it without needing to clear every
new data register; no stale result can publish after restart.

Current-source unit run `/tmp/fsa-normalize.QYsVb1` exits 0 with source hashes
verified: 120 normalization transactions, 133120 checked output words, 14 invalid
cases rejected, maximum scaled division error 1.89689e-7, zero tolerance failures,
437358 cycles; 114 reciprocal reset/restarts and 5 product-boundary reset/restarts
including the new held-result boundary. Evidence:
`evidence/normalize-publication-unit`. Integrated model and physical acceptance
remain pending; no 150MHz improvement is claimed from this functional test.

## Isolated control-path physical comparison (running)

The previous `measure_normalize.sh` measures registered arithmetic only; it does
not cover the cross-lane validity/publication control found above. The new
`measure_normalize_control.sh` includes the complete normalization controller,
with identical registered I/O wrappers for both versions. Only external pad paths
are false-pathed; internal arithmetic, fault checking, state and publication
register paths remain timed at 6.667 ns. This is not the board constraint set.

```bash
# Arithmetic generated with reciprocal FMA stages=2 and product stages=2.
git show fcb9f7ce:prototypes/standard_attention/normalize.sv > /tmp/normalize-before.sv
bash prototypes/standard_attention/measure_normalize_control.sh \
  /path/to/NormalizeArithmetic.sv /tmp/normalize-before.sv
bash prototypes/standard_attention/measure_normalize_control.sh \
  /path/to/NormalizeArithmetic.sv prototypes/standard_attention/normalize.sv
```

Frozen comparison outputs: before `/tmp/fsa-normalize-control-timing.6ulGxs`,
after `/tmp/fsa-normalize-control-timing.ZaDrai`. Both are running; no improvement
is established yet. The runner snapshots inputs and reports utilization, timing,
route status and exceptions with post-run input hash checks.

New integrated package `/tmp/fsa-package-normalize-publish-01` passes packaging,
source hashes and lint (57 modules), bundle SHA256
`a4e06158d08c5cf57cdfeaad195da1b764dabf361e29271b72d04f09885c5e92`.
Full-core regression and original DeepSeek case 672 replay are running against
this bundle. This package contains the PV FTZ fix as well as the publication cut;
all prior full-board runs remain frozen predecessors.

## Integrated functional acceptance

The new package passes the full-core fixture at
`/tmp/fsa-packaged-attention.8NKKCt`: 29 tiles, 17 final jobs, 6 rejects,
224474 cycles versus 223641 before the publication cut (+833 fixture cycles),
unchanged mixed error 2.57985208e-5 and memory AR512/R7200/AW137/W1888/B137.
Control reads rise to 30437 due to the additional wait. Exact case 672 at
`/tmp/fsa-deepseek-captured-attention.REZ9OP` also passes: mixed error
2.66367657e-12, 15264 cycles versus 15117 before the cut. Both exit 0, verify
source hashes, and pass independent first-tile Python FP64/readback checks.
Evidence: `evidence/normalize-publication-integrated` and
`evidence/normalize-publication-case672`. These cycle increases are explicit
latency costs, not evidence of throughput improvement.

The first isolated physical comparison attempts stopped before synthesis:
Vivado 2020.2 rejects `read_verilog -define` outside compilation-unit mode.
The runner now adds the explicit macro to each frozen normalization source copy;
no arithmetic, timing constraint or repository RTL is changed by that workaround.
Fresh before/after runs are `/tmp/fsa-normalize-control-timing.uHMVN6` and
`/tmp/fsa-normalize-control-timing.YLGziZ`; both have entered synthesis. Original
failed attempts remain intact. Full physical benefit and full model schedules
for the publication candidate are still pending.

## NM37 elaboration acceptance

The publication candidate completes baseline/legacy/standard generation and RTL
lowering at `/tmp/fsa-nm37-attention-elaboration.pt4wnU` (exit 0, all source
hashes verified). Structural audit confirms unchanged legacy RTL apart from
ordering, one standard core with one 16x16 array, control address width 32 and
memory data/address/local-ID widths 256/34/2. Evidence is archived under
`evidence/normalize-publication-elaboration`. The actual generated startup-path
simulation and the 1024-KV long-context regression are running; neither is
claimed complete here. This is not routed timing or board acceptance.

## Routed isolated control comparison

Both frozen Vivado runs completed routing and checkpoint writing. At 6.667 ns:

| Metric | Before | Publication register |
|---|---:|---:|
| Setup WNS / TNS (ns) | +0.055 / 0 | +0.235 / 0 |
| Hold WHS / THS (ns) | +0.041 / 0 | +0.042 / 0 |
| Pulse slack (ns) | +3.058 | +3.058 |
| LUT | 15835 | 15041 |
| Registers | 6324 | 6869 |
| DSP | 34 | 34 |
| Routing errors | 0 | 0 |

The original worst path runs from multiply lane 8 rawFMA alignShiftAmt2 to
out_bits[333]/CE (23 levels, 6.509 ns: logic 1.826 / route 4.683). The new worst
path is reciprocal FMA alignShiftAmt2 to factors[9][12]/CE (25 levels, 6.327 ns:
logic 2.186 / route 4.141). Thus the publication path is no longer the worst in
this isolated placement. This supports further full-board evaluation, not a
frequency or model throughput claim. OOC clock-source/partition-pin warnings
mean the wrapper cannot reproduce board clock skew or global congestion; both
use identical external-pad false paths and time internal register paths.

Both shell launchers exited 1 **after** Vivado completion because the runner
hashed its relative `$0`, then checked hashes from the result directory. Original
failed logs are preserved. Before changing the runner, all frozen file hashes
(including the exact original runner) were independently verified from the
repository directory; the separate `verified-from-repository.log` records that
recovery. No success seal was manufactured. The runner now hashes its absolute
path, preventing this directory-dependent failure on subsequent runs. Evidence:
`evidence/normalize-publication-physical`. Full-board implementation of the
publication package has been launched from accepted elaboration `pt4wnU`;
physical acceptance remains pending.

## Generated startup-path regression

`/tmp/fsa-nm37-startup-path.hdgGcc` exits 0 and verifies all input hashes.
The generated NM37 control/memory/startup fixture passes 29 tiles, 17 final jobs,
5 rejects, and 119 blocked-before-startup-completion checks with independently
phased 150:100 clocks. Mixed error remains 2.57985208e-5, absolute error
2.59773347e-5, at 226971 fixture cycles. Synthetic XDMA reads/writes and
simultaneous AXI demand are exercised. Evidence:
`evidence/normalize-publication-startup`. This digital simulation does not
validate the HBM PHY, routed CDC, or actual board startup. The new full-board
run is `/tmp/fsa-nm37-standard-implementation.NBJ5Ux`; it remains pending.

## Completed 1024-KV regression

`/tmp/fsa-long-attention.5JxaAr` exits 0, with package and final input hash
verification. It completes 128 tile checks and two causal d128 tasks across
1024 KV tokens, 2 final writebacks, mixed/absolute error 4.90143848e-7,
1797823 fixture cycles. The scope is one prefill-tail query block and one
single-query decode task with no reset between tasks, not all 1024 prefill
queries or model inference. The cycle total includes fixture handshakes and
polling; its difference from earlier fixtures is not an application speedup.
The exported metadata describes the first tile while output describes final
completion, so the single-tile Python checker is intentionally not applied.
Per-tile C++ oracle checks cover both tasks. Evidence:
`evidence/normalize-publication-long-context`.

## Whole-board synthesis comparison (not physical acceptance)

The frozen publication run `NBJ5Ux` completes synthesis and the two post-synthesis
reports, then enters logic optimization. Setup WNS is +0.303 ns / TNS 0 / zero
failing endpoints. Hold WHS is -0.891 ns / THS -12791.342 ns / 289392 failing
endpoints. Pulse slack is -0.102 ns with 8 failing endpoints. These are
pre-placement estimates, not proof of a usable board image.

| Synthesized resource | PV-FTZ before publication (`G3vGhc`) | Publication (`NBJ5Ux`) |
|---|---:|---:|
| Whole board LUT | 422443 | 413867 |
| Whole board logic LUT | 411652 | 403076 |
| Whole board LUTRAM / SRL | 10106 / 685 | 10106 / 685 |
| Whole board FF | 278195 | 265016 |
| Whole board DSP / RAMB36 | 514 / 60 | 514 / 60 |
| Normalization hierarchy LUT | 15917 | 14905 |
| Normalization hierarchy FF | 4851 | 5337 |
| Normalization hierarchy DSP | 34 | 34 |

Normalization shows the expected extra-register cost (+486 FF in this hierarchy)
and fewer LUTs (-1012). Whole-board FF falls despite that local increase; do not
attribute the whole-design delta solely to the added registers or use it as a
final physical resource claim. Each is an independent global synthesis run;
retiming/optimization and hierarchy accounting affect comparisons. Routed
resource and timing results are pending. Original reports, tool version and
frozen input manifests are archived under
`evidence/normalize-publication-synthesis`; original runs remain untouched.

## Complete DeepSeek capture replay

`/tmp/fsa-deepseek-captured-attention.DhAmWq` exits 0 with 1344 original case
indices in exact order and full input-hash verification. The complete selection
manifest confirms DeepSeek provenance despite the shared C++ fixture's generic
Qwen log label. This frozen normalization-publication package completes
1344 tiles/jobs in 20403196 simulated cycles, mixed error 1.97532387e-5 and
absolute error 2.83503328e-5. Error is unchanged from its PV-FTZ predecessor;
cycle count increases from 20230975. This is not an end-to-end speedup.

Independent Python FP64 checking of the first exported tile (2048 values) gives
mixed error 4.888710746914215e-7 and absolute error 6.148860318688776e-7. This
second check covers only that tile, not all 1344. Evidence:
`evidence/normalize-publication-deepseek-all`. Qwen full replay and physical
acceptance remain pending; neither score-prefetch acceptance nor FPGA model
closed-loop inference follows from this result.

## Complete Qwen capture replay

voCXGB exits 0: all 1792 cases in exact order, all recorded input hashes
verified. It completes 1792 tiles/jobs in 27178839 simulated cycles, mixed
error5.75202911e-5 and absolute1.14830723e-4, unchanged error from PV-FTZ
predecessor (26949778 cycles). Both Qwen and DeepSeek full captured-input
schedules now pass for this frozen normalization-publication bundle.
Independent first-tile Python FP64 checking also passes; its scope is one
tile, not the full replay. Evidence: `evidence/normalize-publication-qwen-all`.
This does not establish score/PV-prefetch acceptance, actual FPGA model
feedback, model quality, physical closure or performance speedup.

## Final routed failure

Frozen run `NBJ5Ux` has terminated. All frozen input hashes independently pass.
Its final reports show WNS-1.305ns/TNS-44247.109ns and89761 setup failures out
of584166 endpoints. Hold and pulse slacks are0.000ns with zero violations.
All679258 nets are fully routed with zero routing errors.

Worst setup path is PV `result_reg[6][12]/C` to
`shadow_reg[99][198]/CE`:7.689ns data delay, logic0.511ns and route7.178ns
(93.354%), six LUT levels, clock skew-0.142ns. This is a PV write-enable
control path with dominant routing cost, not a newly identified long multiply
chain. It strengthens the motivation for the later compact bank-storage
experiment, whose own placement and routing still require acceptance.

Final resource counts: LUT407924 (logic398297,LUTRAM9165,SRL462),
FF264247,DSP514,RAMB36=60. DRC reports1742 findings:817/385/514 DSP pipeline
warnings, one BUFG cascade warning, one no-routable-load warning and24 advisory
findings; no Error/Critical severity in its summary. CDC/exception reports are
retained, not declared closed because routing succeeded.

Vivado explicitly terminates on `Global max timing failed; reports retained`.
The old non-frozen Bash launcher subsequently exhibits the known script-read
offset failure (`-ip-vivado-tcls: command not found`) and records exit127.
The redirected outer implementation log therefore contains the launcher error;
the complete underlying `design/vivado.log` preserves the tool run and timing
failure. Do not replace127 with an invented successful or timing-only exit.
The current bank-swap run uses the frozen launcher introduced earlier.

Evidence: `evidence/normalize-publication-routed-failure`, including all final
audit reports, both logs, original input manifest, actual exit code and hashes.
No bitstream was exported or programmed.
