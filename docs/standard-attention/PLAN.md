# Deliverable plan and acceptance gates

## Final objective

Execute a real pretrained causal language model with FSA computing its attention
on the NM37 16x16 array. Initial target: Llama-3.2-1B d64; follow-up: Qwen3-0.6B
and DeepSeek-R1-Distill-Qwen-1.5B d128. Model revision, tokenizer, framework,
configuration and dtype conversions must be pinned before claiming model support.
Keep projection, RoPE/model-specific QK processing, MLP and sampling on host first.
No claim of full-model acceleration follows from an isolated attention benchmark.

## Milestones

| Gate | Deliverable | Evidence required | Current state |
|---|---|---|---|
| G0 | Semantic contract | Explicit absolute-position mask, GQA, odd tails, empty-row behavior, SDPA comparisons | CPU oracle and tiled specification pass |
| G1 | FP32 dimension-slice accumulation | Actual EasyFloat RTL, retained FP32 partials, rounding and cancellation checks, delayed responses | Connected real-mesh d16/d64/d128 bounded-domain accumulation passes; special-value/reference coverage pending |
| G2 | Production datapath | Score extraction before CMP conversion, partial accumulation, finalize, mask, value slices, matching scale paths | Connected controller/dot/scale/mask/online/PV/normalization prototype implemented; AXI V read and output writeback connected in simulation; autonomous Q/K loading and shared-read wrapper pass isolated tests; explicit NM37 standard frontend/wiring now elaborates; full-interconnect runtime and physical acceptance pending |
| G3 | Full accelerator simulation | d16 legacy regression and d64/d128 masked tests, prefill/decode, repeated jobs; bit-accurate arithmetic oracle | In progress: generated control/adapter/core/memory components pass bounded concurrent tests; generated startup passes digital tests; complete model schedules and vendor boundaries pending |
| G4 | Routed board implementation | New source/JAR provenance, full setup/hold checks, resource comparison, exported image hashes | Original chain fails synthesis timing. Complete online/PV/normalization/finalize pipeline passes whole-core RTL and structural checks; fresh full implementation running. Isolated PV and normalization pass 150MHz; this does not establish board timing (score-finalize-staged-review.md) |
| G5 | Board attention | Loaded image/device confirmation, reference checks, task counters, transfer/API/hardware times | Not started for standard attention |
| G6 | Real model integration | Single-layer outputs then prefill logits then generation; explicit FPGA call accounting and no hidden fallback | GQA/cache and pinned Transformers random-weight prefill/decode dispatch pass software emulation; fixed pretrained Qwen3 four-token software-protocol smoke complete (112 calls/trajectory, matching tokens); Llama access HTTP401; no FPGA model run |
| G7 | Fair performance report | Same inputs and dtype policy, CPU baseline, cold/warm calls, TTFT, decode per-token time, end-to-end generated tokens/s | Not started |

G2 cannot be marked passed by standalone SystemVerilog prototypes. G6 cannot be
marked passed by random QKV or a CPU-only KV adapter. Physical acceptance and
loaded-board identity cannot be inherited from the old d16 IFETCH image.

## Current checkpoint and next integration gate

* Connected prototype: real controller/SRAM/PE → FP32 sliced scores → scale/mask
  → online PWL64 softmax → FP32 PV → final normalization.
* Outer task ownership coordinates the differing internal commit points; any
  child fault blocks continuation until reset. Final output is accepted as a
  whole task only after successful final-tile completion.
* Isolated AXI V fetch now supplies the complete prototype from a behavioral
  256-bit memory model; combined read/compute/write acceptance passes 32 final tasks.
* Output writer now receives real attention output in the isolated harness;
  final completion joins compute/V success with the last successful AXI B.
* Standalone Q/K fetch and explicit FP16 packing now pass independent tests.
  Descriptor/dispatch requirements are documented, not yet production implemented.
* Autonomous prototype now connects Q/K preload to actual SRAM, validates the
  descriptor before reads and issues LOAD/reserve/DOT on ready/valid handshakes.
  See autonomous-review.md for independent acceptance and its limits.
* Shared-read prototype routes Q/K and V on one AXI256 interface; independent
  concurrent-owner and complete attention checks are recorded in shared-read-review.md.
* SA01 AXI-Lite descriptor mailbox and host protocol pass independent tests;
  its real-core wrapper now passes actual AXI-Lite runtime simulation (see mmio-runtime-review.md).
* A guarded real-core wrapper now adds fixed physical admission, automatic
  startup flush and write-response ID protection; see board-guard-review.md.
  The wrapper is now included in the experimental NM37 standard configuration; physical acceptance remains pending.
* Full-address AXI32-subset control adaptation now has isolated and real-core
  simulation coverage (control-bridge-review.md). Production widths and NM37 wiring now elaborate; generated control-path runtime now passes (nm37-control-path-review.md).
* NM37 standard mode now connects separate control/memory nodes and packages
  a single namespaced real core; default legacy structure is checked against
  its parent. See nm37-integration-review.md for elaboration-only limits.
* Generated NM37 crossbar now passes synthetic dual-master ID/data/error/echo
  routing, backpressure and coordinated queued-write reset tests; see
  nm37-xbar-review.md. Real-core-through-memory-chain runtime now passes with XDMA idle
  (nm37-memory-path-review.md). Real attention with synthetic XDMA-side
  reads now passes (nm37-read-contention-review.md). Simultaneous synthetic
  XDMA-side reads and writes also pass (nm37-rw-contention-review.md);
  generated control Buffer/adapter and memory components now pass combined
  runtime (nm37-full-path-review.md). Generated HBM startup now passes
  standalone and combined digital tests (nm37-startup-path-review.md);
  vendor/physical acceptance remains pending.
* Generated UserYanker ownership tests confirm unowned R/B responses trigger simulation assertions, not synthesized recovery (nm37-response-ownership-review.md). Coordinated reset passes at this component boundary; live-board recovery remains unaccepted.
* SA01 single-head multi-tile host scheduler now passes software protocol emulation, including tails/decode and failure poisoning (host-scheduler-review.md); not board transport acceptance.
* Experimental persistent XDMA transport and explicit mmap readback protocol pass software fault tests (xdma-transport-review.md); no board access performed.
* Next: validate physical host
  transport, and run full-system
  legacy and standard-attention regression. One-query-block prototype tests
  cannot establish complete accelerator or real-model support.
* Integrator archives frozen-source evidence and makes local commits only.
  No push or board programming.

## Validation policy

Legacy d16 mode must remain selectable and its prior results remain intact.
For new arithmetic, distinguish bitwise agreement with its arithmetic oracle
from bounded error against FP32 SDPA. Establish numeric thresholds from test
vectors and real model output distributions, rather than selecting them after
seeing a failure. Reject NaN/Inf input until explicitly supported. Empty masked
rows have defined zero output. All dtype conversion and fallback policies are
explicit. Report CPU reference execution separately from FPGA execution.

The source-controlled tests emit artifacts in new output directories. No build,
log, bitstream or old result is overwritten. Programming remains operator-driven.

* Physical follow-up: registered softmax candidate passes standalone reset/recurrence,
  whole-core and selected real-Qwen replay regressions. Fresh full implementation
  is running; see `softmax-staged-review.md`. Frequency acceptance remains open.

* Real-board Qwen entry now exists with pinned artifacts, persistent XDMA, native CPU
  comparison, teacher/free generation, failure evidence and strict accounting.
  57 software tests pass; see `pretrained-board-runner.md`. Board execution remains
  pending an accepted and operator-programmed standard-attention image.

* Qwen2 family dispatch is now audited against installed Transformers 4.51.3 and
  passes random-weight GQA prefill/decode plus window/padding rejection tests.
  Actual DeepSeek pretrained/board acceptance is still pending; see
  `qwen2-adapter-review.md`.

* Real-input RTL coverage expansion is running for all 16 heads of 28 Qwen3
  layers, prefill plus three decode calls (1,792 cases). Captures are complete;
  softmax-only replay passes all 1,792 cases; later pipeline revisions require their own replay acceptance (`qwen-all-heads-decode-review.md`).

* Staged softmax synthesis improves WNS -32.511ns to -8.132ns, still failing.
  New worst path is PV feature selection/FMA/result validation. A three-phase
  PV candidate passes standalone arithmetic/reset tests; integrated/physical
  acceptance pending (`pv-staged-review.md`).

* Internal PV FMA cuts pass isolated routed 150MHz timing (WNS +0.613ns versus
  -2.467ns unpipelined) and full-core regressions. Fresh whole-board implementation
  and 1,792-case captured-model replay are running; isolated success does not
  close G4/G5/G6 (`pv-staged-review.md`).

* Current complete arithmetic package passes whole-core numerical and structural
  checks, while fresh full implementation and selected real-Qwen replay run.
  Generated startup/control/memory concurrent-traffic regression is also being
  rerun for the latest elaboration. See `score-finalize-staged-review.md`.
* New long-context RTL regression runs 64 KV blocks (1024 tokens) for a d128
  prefill-tail query block and a one-token decode query. It reuses the actual AXI
  driver and unchanged PWL/NR and true-exp oracles; it is not complete prefill of
  all query blocks or a pretrained-model run. Results are pending under
  `/tmp/fsa-long-attention.vqRwY8`; run with
  `bash prototypes/standard_attention/run_long_attention.sh <verified-package>`.
  Its diagnostic first-tile metadata does not describe final 64-tile output and
  must not be used with single-tile Python reference scripts.

* The combined arithmetic package now passes the two 1024-KV-token causal RTL
  tasks: 128 tiles, two final writebacks, max mixed error 4.90143848e-7.
  See `long-context-review.md` for exact scope; this does not close full-model or
  complete-prefill acceptance. Selected real-Qwen 28-input replay and generated
  startup/concurrent-memory regression also pass; full all-head replay and
  complete physical implementation are still running.
