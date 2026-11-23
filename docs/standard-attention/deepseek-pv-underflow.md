# DeepSeek full-head replay: legitimate PV underflow rejected

The latest QK-staged package's DeepSeek replay terminated with exit 1 after
cases 0–671 passed. Task 673 (case 672) fails at cycle 10165619. This is a failed
1344-case run, not a partial acceptance. Original source hashes still verify.
Package SHA256: `7e5425eead04636df9d4ef92b090488c281c53cc6f3697cf1f3a657aa1dd52a7`.

Case 672 is step 2, layer 0, Q head 0 / KV head 0, d128, query position 7,
KV length 8. A copy of the compiled model plus diagnostic-only C++ changes
reproduces it alone after reset at cycle 3005 / job 1. Therefore the failure does
not require history from 672 prior jobs. Shared test sources and live runs were
not modified. Original run: `/tmp/fsa-deepseek-captured-attention.0l73SX`;
diagnostic copy: `/tmp/fsa-deepseek-case672-debug01`.

The error chain terminates in PV, not QK, softmax, memory, or address logic.
PV is in FAULT, feature 0, key 0; underflow lane mask is 1. Captured operands:

| Field | FP32 bits | Meaning |
|---|---|---|
| weight | 00d78a6e | 1.97942909e-38, normal |
| V | be29f18c | -0.165960491, normal |
| accumulator | 00000000 | zero |
| result | 80000000 | negative zero after EasyFloat FTZ |

The real product is about -3.28507023e-39, below the minimum normal FP32 value
1.17549435e-38. `pv_accumulate` deliberately rejected every detected nonzero
underflow in the earlier bounded-domain prototype. This policy is too restrictive
for these real-model values. The post-fault `bad_value` signal is irrelevant when
the VALUES handshake is inactive; the latched arithmetic result and underflow
flag establish the active error condition.

Required repair: explicitly define PV-result FTZ semantics, permit normal-input
FMA results flushed to signed zero, retain overflow/NaN/Inf/invalid-input guards,
and verify each-FMA FTZ recurrence including subsequent additions and history
rescaling. Do not increase the existing true-exp tolerance or claim all-head
support from the selected 28-case pass. Rebuild and replay the failing real case,
then the complete latest model schedules and physical implementation for any
changed RTL. Current physical builds remain useful measurements of their frozen
sources but cannot certify a subsequent functional repair.

Evidence in `evidence/deepseek-pv-underflow`: full failed stdout, exact case
metadata, isolated diagnostic output, C++ diagnostic patch, original source hashes
and successful post-failure hash verification. The full-run failure message was
on stderr: `FAIL MMIO attention unexpected hardware error STATUS cycle=10165619
job=673`; the isolated log captures both streams. No board was accessed.

## Candidate repair and unit acceptance

PV now accepts valid zero FMA results with an underflow indication. It still
rejects nonfinite and subnormal outputs, nonfinite/subnormal inputs, overflow,
invalid order/context and indices. No pipeline stages or true-exp tolerances
changed. The independent unit oracle applies IEEE FP32 FMA then signed FTZ after
each operation; it does not simply ignore errors. Added cases cover positive and
negative tiny products, the exact failed operands, continued nonzero accumulation,
and retained-history rescaling below minimum normal.

Fresh unit run `/tmp/fsa-pv-accumulate.CagRlQ` exits 0: 187 tiles, 65024 output
words, 6184 stall checks, 25 rejected invalid transactions, 115 resets including
85 arithmetic phase abort/restart cases, 372539 cycles. Source hashes verify.
Evidence: `evidence/pv-result-ftz-unit`. Integrated real-case replay and fresh
physical acceptance remain required; the unit pass does not close the failure.

## Integrated real-case repair check

New package `/tmp/fsa-package-pv-result-ftz-01` (57 modules, lint/source hashes
pass), bundle SHA256
`43ba5aff2a9b4b20f9741c40ad6618e3d0182d21140ac679ed6b9d10173fb23b`,
passes original case 672 through the actual packaged AXI control/memory/core.
Run `/tmp/fsa-deepseek-captured-attention.48NUh7` exits 0 with post-run source
verification: 1 final task, 15117 cycles, true-exp mixed error 2.66367657e-12,
absolute error 4.44777548e-12. Independent Python FP64 and layout/oracle checks
also pass. Evidence: `evidence/deepseek-pv-ftz-case672`.

Reproduce a selected original case without altering its capture manifest:

```bash
bash prototypes/standard_attention/run_deepseek_captured_attention.sh \
  /path/to/verified-package /path/to/full-deepseek-captures --case 672
```

The runner validates all original files first and creates a recorded one-case
view. `selection.json` maps the fixture's local case 0 back to original case 672
and explicitly sets `complete_capture_replay=false`. Omitting `--case` runs the
whole capture. Neither a selected-case pass nor the raw C++ family name "Qwen"
changes the pinned DeepSeek model identity or constitutes full-model acceptance.
Fresh complete DeepSeek replay and whole-core regression are now running for
this package; previous physical runs retain the old nonzero-underflow rejection
policy and cannot certify this repair.

The same FTZ bundle also passes whole-core regression at
`/tmp/fsa-packaged-attention.MUgT6D`: 29 tiles, 17 final jobs, 6 rejected/fault
fixtures, 223641 cycles, true-exp mixed error 2.57985208e-5. AXI traffic counts
remain AR512/R7200/AW137/W1888/B137; source verification and independent Python
first-tile checks pass. Cycles and maximum error match the preceding QK-staged
fixture. Evidence: `evidence/pv-ftz-integrated`. New complete Qwen/DeepSeek replays
and NM37 elaboration are running; no physical or board acceptance is implied.

Fresh NM37 elaboration `/tmp/fsa-nm37-attention-elaboration.WdCgB7` completes
with source hashes and structural audit passing: default legacy RTL unchanged
apart from ordering, exactly one standard core / 16x16 array, control address32,
memory256/address34/localID2. Evidence: `evidence/pv-ftz-elaboration`.
Full implementation is running at `/tmp/fsa-nm37-standard-implementation.G3vGhc`;
generated startup regression at `/tmp/fsa-nm37-startup-path.9QClJN`. Complete
Qwen/DeepSeek replays and the 1024-KV long-context test are also pending. These
jobs use the new FTZ bundle and do not overwrite earlier failed results.

Generated startup regression `/tmp/fsa-nm37-startup-path.9QClJN` completes exit 0
with source checks passing for the FTZ elaboration: 29 tiles, 17 final jobs,
5 rejection/fault cases, 226215 cycles, mixed error 2.57985208e-5. Synthetic
XDMA-side reads/writes complete 84365/55277 transactions, with simultaneous
AR/AW demand on 507/534 cycles. There are 119 blocked-before-HBM-completion
checks under independently phased 150:100 clocks. Evidence:
`evidence/pv-ftz-startup`. These generated digital boundary tests are not vendor
PHY simulation, actual board CDC acceptance or physical timing proof.

The FTZ long-context regression also completes: 128 tiles / two d128 causal
1024-KV tasks, 1798110 cycles, mixed error 4.90143848e-7, verified source hashes.
See `long-context-review.md` and `evidence/pv-ftz-long-context` for exact scope.
Full model replays and physical acceptance remain open.

## Full 1344-case replay of the PV-FTZ repair completed

The frozen PV-FTZ package SHA256
`43ba5aff2a9b4b20f9741c40ad6618e3d0182d21140ac679ed6b9d10173fb23b`
completes `/tmp/fsa-deepseek-captured-attention.eR4wrA` with exit 0. All 1344
original case indices occur exactly once and in order, including the former
failure at 672. Final source/input hash checks pass, and `selection.json`
confirms the complete original capture rather than a selected subset.

Result: 1344 tiles/jobs, 20230975 simulation cycles, maximum mixed error
1.97532387e-5 and absolute error 2.83503328e-5 against the fixture's reference.
The capture covers all 28 layers × 12 query heads × four short-trajectory steps
of pinned DeepSeek-R1-Distill-Qwen-1.5B. The generic C++ harness prints
“Qwen”; model identity comes from the independently validated DeepSeek capture
manifest and source hashes, not that label. Independent Python FP64 verification
also checks the exported first tile only. Evidence:
`evidence/deepseek-pv-ftz-all-heads`.

This demonstrates the FTZ fix survives the complete recorded schedule, not only
a reset-isolated reproduction. It remains captured-input RTL replay: outputs
are not fed into subsequent model layers and no FPGA is used. This result
does not accept the later normalization-publication package, whose own full
replay remains running. Physical implementation and real-board/model acceptance
remain required.

## Same-package Qwen full replay acceptance

The PV-FTZ package's Qwen replay `/tmp/fsa-captured-attention.aUOubY` exits 0.
All 1792 case indices are present exactly once, in original order; every recorded
source hash verifies. It completes 1792 tiles/jobs in 26949778 simulated cycles,
with mixed error 5.75202911e-5 and absolute error 1.14830723e-4. Independent
Python FP64 verification of the exported first tile gives mixed error
8.4908885963908e-7 (2048 values); that Python check is not a second full-replay
oracle. Evidence: `evidence/pv-ftz-qwen-all-heads`.

Together with the 1344-case DeepSeek pass this closes captured-input replay
for this frozen FTZ package. It does not accept newer normalization-publication
or score-prefetch packages, full model feedback/closed-loop inference, board
numerics, physical timing or end-to-end performance.
