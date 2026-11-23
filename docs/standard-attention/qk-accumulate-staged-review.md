# QK partial-score accumulation pipeline

The all-arithmetic candidate still has synthesis WNS -2.496ns, with a 44-level
indexed partial-score memory -> FP32 FMA(a,1,b) -> held-result path. See
`evidence/all-arithmetic-synthesis`; no routed timing pass is implied.

The candidate captures both operands on the request handshake, enables the
existing two internal FMA stages in `ControllerScoreParts`, waits for their
result, and holds the response until accepted. Each lane retains one outstanding
operation. At request edge t0 operands latch; internal stages sample at t1/t2;
the wrapper captures the settled result at t3 and exposes valid after that edge.
No subsequent request can overwrite pending operands or a held response. Reset
clears pending/full ownership; arithmetic payload registers need not reset to
zero because new valid ownership requires fresh operands and the full wait.

Only the standard-attention score wrapper changes. PE arithmetic/pipeline,
legacy production defaults and the ordered accumulation recurrence are unchanged.
The extra cycles are a frequency tradeoff, not a throughput improvement claim.

Actual controller + BankedSRAM + InputDelayer + 16x16 mesh regression passes
in `/tmp/fsa-controller-score.kJyOBn`: d16/d64/d128 A/B/A, 1792 final scores,
5888 adds, 15360 SRAM-data and 15360 PE-wavefront checks, 400 blocked-response
cycles, seven no-credit rejections, and 6506 fixture cycles. Five additional
request/stage/result boundary reset-and-restart sequences pass, ending at 13511
cycles. Ordered cancellation and precision fixtures are compared bitwise with
the existing reference; tolerance was not changed. Source hashes recheck cleanly.
Evidence: `evidence/qk-accumulate-staged`.

A new package is being generated at `/tmp/fsa-package-qk-accumulate-staged-01`.
Whole-core, generated startup, model-capture replay and new physical results are
still required. Existing running jobs retain their earlier frozen packages and
cannot certify this revision.

```bash
bash prototypes/standard_attention/run_controller_score.sh
bash prototypes/standard_attention/package_attention.sh /tmp/new-qk-staged-package
bash prototypes/standard_attention/run_packaged_attention.sh /tmp/new-qk-staged-package
```

## Integrated follow-up

Package generation/lint passes (57 modules, bundle SHA256
`7e5425eead04636df9d4ef92b090488c281c53cc6f3697cf1f3a657aa1dd52a7`).
Whole-core AXI-Lite/AXI regression passes 29 tiles, 17 final jobs, six rejected
transactions, 7200 read beats and 137 completed write responses. True-exp mixed
error remains 2.57985208e-5 (absolute 2.59773347e-5). Fixture cycles increase from
220344 to 223641; this is not an acceleration claim. Independent first-tile
Python FP64 checking also passes. Evidence: `evidence/qk-accumulate-integrated`.

Board elaboration at `/tmp/fsa-nm37-attention-elaboration.9ecRJv` passes structural
review: default legacy unchanged apart from ordering, standard has one 16x16
array, control address32 and memory256/address34/localID2. Fresh full implementation
is running at `/tmp/fsa-nm37-standard-implementation.aQe8OO`; selected real-Qwen
replay is running at `/tmp/fsa-captured-attention.NCBf3u`. Neither is yet accepted.

## Selected Qwen and generated startup acceptance

The selected 28-layer real-Qwen replay completes at
`/tmp/fsa-captured-attention.NCBf3u`: 28 jobs, mixed error 3.38893771e-5,
absolute error 1.14830723e-4, 425833 cycles (previous candidate 416901).
Independent first-capture Python FP64 and readback checks pass. This is captured
operand replay, not FPGA execution or closed-loop model inference. Evidence:
`evidence/qk-accumulate-qwen`. The independent full 1792-case run is active at
`/tmp/fsa-captured-attention.8wgoqU`; it is not yet accepted.

Generated startup/full-path regression completes at
`/tmp/fsa-nm37-startup-path.JlzOpo`: 29 tiles, 17 final jobs, five rejected cases,
226215 cycles, mixed error 2.57985208e-5. Synthetic concurrent XDMA-side traffic
completes 84365 reads and 55277 writes, with 507/534 simultaneous AR/AW demand
cycles. All 119 blocked-before-startup checks pass with independently phased
150:100 clocks. This is generated digital interface/startup logic plus a memory
fixture, not vendor PCIe/HBM physical hardware. Source verification passes.
Evidence: `evidence/qk-accumulate-startup`.

The [1024-token KV recurrence](long-context-review.md) also independently passes
for this package: 128 tiles, two final tasks without an intervening reset,
mixed error 4.90143848e-7, 1798110 simulated cycles. This covers a prefill tail
and single-query decode, not complete 1024-query prefill or model inference.

## Whole-board synthesis after QK staging

The frozen `aQe8OO` run completes synthesis with setup WNS **+0.303ns**, TNS 0
and zero failing setup endpoints (597649 checked). The preceding candidate had
WNS -2.496ns and 672 setup failures. This is the first nonnegative global setup
summary in this sequence, but it is **pre-placement**, not a routed 150MHz pass.
Hold WHS remains -0.891ns (288256 failing endpoints), pulse-width slack -0.102ns
(eight failures). The combined summary checker correctly reports failure.

| Synthesis resource | Before QK staging | After QK staging |
|---|---:|---:|
| Total LUT | 425616 | 422466 |
| FF | 272069 | 277455 |
| DSP | 482 | 514 |
| RAMB36 | 60 | 60 |

Complete reports, worst setup header, global parsed status and hashes are in
`evidence/qk-accumulate-synthesis`. Full implementation continues independently;
placement, routing, hold/pulse checks, constraints and CDC still require actual
acceptance. No bitstream is approved by this synthesis result.

## Completed historical Qwen full-head replay

The frozen QK-accumulation package (before PV FTZ/publication changes), SHA256
`7e5425eead04636df9d4ef92b090488c281c53cc6f3697cf1f3a657aa1dd52a7`,
completes `/tmp/fsa-captured-attention.8wgoqU` with exit 0 and verified source
hashes. All 1792 case indices appear exactly once in order; 1792 tiles/jobs,
26949778 cycles, mixed error 5.75202911e-5 and absolute error 1.14830723e-4.
An independent FP64 checker also accepts the exported first tile (mixed
8.4908885963908e-7); this additional check is not all-case coverage.
Evidence: `evidence/qk-accumulate-all-heads`. Inputs cover the recorded four-step
Qwen trajectory's 28 layers and 16 query heads, but are replayed captures: RTL
outputs do not drive subsequent model layers. No FPGA or closed-loop model
claim follows, nor does this accept later FTZ/publication packages.
