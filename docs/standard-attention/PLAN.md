# Deliverable plan and acceptance gates

## Final objective

Execute a real pretrained causal language model with FSA computing its attention
on the NM37 16x16 array. Initial target: Llama-3.2-1B d64; follow-up: Qwen3-0.6B
and DeepSeek-R1-Distill-Qwen-1.5B d128. Model revision, tokenizer, framework,
configuration and dtype conversions must be pinned before claiming model support.
Keep projection, RoPE/model-specific QK processing, MLP and sampling on host first.
No claim of full-model acceleration follows from an isolated attention benchmark.

## Delivery checkpoint

The planned model/board executions and independent numerical/performance audits
are complete. [Final requirement review](final-delivery-review.md) records
experimental delivery and explicit unexecuted physical recovery boundaries.
Historical checkpoint text below does not imply running jobs. No production
release, broad quality or CPU speedup claim is made.

## Actual FPGA update

Operator-confirmed programming and exclusive151 `xdma0` access now allowed
real tests: eight attention cases/24 tiles pass; both Qwen3 and DeepSeek completed
four-token teacher-forced/free FPGA generation with matching native CPU tokens.
The complete frozen six-case baseline is retained in [expanded-baseline.md](expanded-baseline.md); the active host candidate is documented in [host-prepared-gqa.md](host-prepared-gqa.md). See [actual board evidence](board-results-151.md). This supersedes historical
“board pending/no FPGA run” checkpoint notes below. Production recovery,
broader quality and physical recovery remain outstanding. Llama Instruct user-provided weights now pass first software/FPGA,32/128 full-prefix and fixed-date chat pairs; see [Llama acceptance](llama-instruct-acceptance.md).

## Milestones

| Gate | Deliverable | Evidence required | Current state |
|---|---|---|---|
| G0 | Semantic contract | Explicit absolute-position mask, GQA, odd tails, empty-row behavior, SDPA comparisons | CPU oracle and tiled specification pass |
| G1 | FP32 dimension-slice accumulation | Actual EasyFloat RTL, retained FP32 partials, rounding and cancellation checks, delayed responses | Connected real-mesh d16/d64/d128 bounded-domain accumulation passes; special-value/reference coverage pending |
| G2 | Production datapath | Score extraction before CMP conversion, partial accumulation, finalize, mask, value slices, matching scale paths | Connected controller/dot/scale/mask/online/PV/normalization prototype implemented; AXI V read and output writeback connected in simulation; autonomous Q/K loading and shared-read wrapper pass isolated tests; explicit NM37 standard frontend/wiring passes generated interconnect simulation and experimental routed/export checks; actual eight-case board attention and two pretrained-model paths now exercised |
| G3 | Full accelerator simulation | d16 legacy regression and d64/d128 masked tests, prefill/decode, repeated jobs; bit-accurate arithmetic oracle | Current bank-swap candidate passes whole-core, generated startup/concurrent traffic and consecutive prefill-tail/decode across 1024 KV tokens; DeepSeek1344 and Qwen1792 captured cases both pass. Actual board attention/model evidence is recorded below; physical fault recovery remains pending |
| G4 | Routed board implementation | New source/JAR provenance, full setup/hold checks, resource comparison, exported image hashes | Clean-source assembly and byte-identical PV-prefetch core/board regeneration pass. Current bank-swap candidate shows whole-board synthesis LUT384711/FF134995 versus predecessor413962/266120; PFSulk now exits0 with routed setup/hold/pulse passing; Experimental CDC/constraint review, all14 bus-skew checks and bitgen pass; production reset/retrain remains pending; actual experimental board attention/model checks now pass. Earlier QK/PV-FTZ routed setups fail at -1.781/-2.425 ns; current image is experimental, not release-approved |
| G5 | Board attention | Loaded image/device confirmation, reference checks, task counters, transfer/API/hardware times | Eight real FPGA cases pass, d16/d64/d128, causal prefill/decode/tails/empty KV; 24 completed tiles |
| G6 | Real model integration | Single-layer outputs then prefill logits then generation; explicit FPGA call accounting and no hidden fallback | Pinned Qwen3 and DeepSeek pass short and multi-block software trajectory checks; selected real-input RTL replay passes for both. FTZ and normalization-publication complete both model all-head RTL replays; score-prefetch also passes both complete model capture sets. Current bank-swap DeepSeek1344/Qwen1792 replays pass; predecessor results do not certify it. The original Llama base checkpoint was inaccessible; the user-provided Instruct variant now passes actual6/32/128-token software/FPGA cases; Qwen and DeepSeek now each pass actual FPGA smoke plus the six-case expanded baseline, with CPU-matching tokens across60 measured pairs; both models’256/512/1024-query inputs now pass saved-trajectory checks; broader quality remains pending |
| G7 | Fair performance report | Same inputs and dtype policy, CPU baseline, cold/warm calls, TTFT, decode per-token time, end-to-end generated tokens/s | Six frozen workloads completed10 measured CPU/FPGA pairs each after cold/3 warmups; tokens match. FPGA is slower in all baseline cases. The prepared-GQA six-case comparison completed and is retained within tested scope. All four opt-in causal-prefix repeated pairs are independently checked; see prefix-performance-acceptance.md. See baseline-snapshot-20261124.md and causal-prefix-proposal.md |

G2 cannot be marked passed by standalone SystemVerilog prototypes. G6 cannot be
marked passed by random QKV or a CPU-only KV adapter. Physical acceptance and
loaded-board identity cannot be inherited from the old d16 IFETCH image.

## Current remaining execution order

1. Preserve the completed same-source cb5c4d3f full/prefix repeated matrix and
   independent raw-sample/source/logit/traffic reviews. Retain prefix opt-in
   within tested scope; see prefix-performance-acceptance.md.
2. Preserve the independently checked six Qwen/DeepSeek256/512/1024 paired
   contexts and eight diverse-prompt board pairs. They do not establish broad quality.
3. User-provided Llama Instruct now passes actual6/32/128 input and fixed-date
   chat paired trajectories. Both32/128 repeated performance pairs independently
   pass, as do16-output decode/chat and256/512-input numerical pairs.1024 full
   and prefix now pass independent source/logit/traffic review. All five finite
   extension pairs are complete. EOS-aware framework-generation full/prefix
   results now independently pass source/reference/logit/traffic audits and
   stop at token8 EOT. See llama-extension-results.md
   and standard-generate-review.md. The base checkpoint
   remains a distinct model identity, not silently replaced.
4. Extend host interruption checks without touching the live device. Physical
   outstanding-DMA quiescence and coordinated PCIe/fabric/HBM recovery require
   a separately verified procedure; no automatic reset/programming is authorized.
5. Update local reproducibility and acceptance records with precise tested scope,
   preserving all prior outputs. The overall objective remains incomplete.

## Historical integration checkpoints (superseded by the current milestone table)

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

See [exception/reset coverage](exception-reset-coverage.md) for current candidate
evidence, host poisoning behavior and the unaccepted physical recovery boundary.

Legacy d16 mode must remain selectable and its prior results remain intact.
For new arithmetic, distinguish bitwise agreement with its arithmetic oracle
from bounded error against FP32 SDPA. Establish numeric thresholds from test
vectors and real model output distributions, rather than selecting them after
seeing a failure. Reject NaN/Inf input until explicitly supported. Empty masked
rows have defined zero output. All dtype conversion and fallback policies are
explicit. Report CPU reference execution separately from FPGA execution.

The source-controlled tests emit artifacts in new output directories. No build,
log, bitstream or old result is overwritten. Programming remains operator-driven.

## Historical pre-board candidate checkpoint (superseded)

The current candidate replaces the PV all-entry result copy with two alternating
payload banks. Package SHA256:
`f91a08048b77b3cb80e990ae33dea1c6dc8cbb936591f8a363c4fb45f30b2e49`.
Unit, whole-core, generated startup, structural elaboration and consecutive
1024-KV prefill-tail/decode regressions pass. The long-context test covers
128 tiles and two final writes, not full 1024-query prefill. Matched standalone
PV synthesis reduces FF from 139703 to 8889 and LUT from 53854 to 24288,
using distributed RAM; these are not whole-board resource or frequency results.

Its own complete Qwen/DeepSeek replays and full-board implementation `PFSulk`
remain running. See `pv-bank-swap-review.md`. There is no accepted standard
attention bitstream or FPGA closed-loop model result.

### Preserved PV-prefetch predecessor

The previous candidate registers PV output before normalization validation.
Package SHA256:
`f0ae4ed08c49598a99a2bc82d08c7813c3aa95b8da98858427a8ce0000ed847c`.
Unit, whole-core, selected DeepSeek, generated startup, elaboration and
128-tile long-context tests pass. The complete DeepSeek replay also passes
1344 cases with independently checked hashes. Qwen also passes all1792
ordered cases with verified hashes. Full routing remains a separate running job. Placement shows PV-dominated congestion;
see `pv-prefetch-review.md`. Earlier or later package results do not certify it.

### Score-prefetch predecessor

This preserved candidate adds registered score-memory output before online
softmax validation; package SHA256
`2ada09125a53a183a9ddd976d5e56ce4054b6faf586092fb80a24bcd276514bb`.
Whole-core, original DeepSeek case 672, structural elaboration and generated
startup/concurrent-memory regressions pass. Its 128-tile / two-task 1024-KV
long-context regression also passes (mixed error 4.90143848e-7, verified hashes).
Full Qwen (1792 cases) and DeepSeek (1344 cases) replays now pass with
verified ordered indices and source hashes. Whole-board implementation remains
pending. See
`score-prefetch-review.md`; the added load cycles are not a measured speedup.

### Preserved normalization-publication predecessor

The preceding frozen integration candidate includes the normalization publication register,
with package SHA256
`a4e06158d08c5cf57cdfeaad195da1b764dabf361e29271b72d04f09885c5e92`.
It contains PV-result FTZ, internal PV/softmax/normalization/score-finalization/QK
staging. Legacy PE defaults remain unchanged. See
`normalize-publication-review.md` for precise latency costs and evidence.

* This exact package passes whole-core, DeepSeek original case 672, NM37
  elaboration/structural audit and generated startup/concurrent-memory simulation.
* Its long-context regression passes at `/tmp/fsa-long-attention.5JxaAr`: 128
  tiles / two tasks, mixed error 4.90143848e-7, verified hashes. Scope is one
  prefill-tail query block plus one-query decode across 1024 KV tokens.
  Its full captured-input replays are Qwen 1792 cases at
  `/tmp/fsa-captured-attention.voCXGB` and DeepSeek 1344 cases at
  `/tmp/fsa-deepseek-captured-attention.DhAmWq`; DeepSeek passes all 1344
  cases with verified hashes (mixed error 1.97532387e-5). Qwen also passes
  all 1792 cases with verified hashes (mixed error 5.75202911e-5).
* Its frozen whole-board implementation is
  `/tmp/fsa-nm37-standard-implementation.NBJ5Ux`. Isolated routed control timing
  is +0.235 ns versus +0.055 ns before the publication register; this does not
  prove board timing. Its final routed WNS is-1.305ns with89761 setup
  failures; hold/pulse pass. See `normalize-publication-review.md` for final
  reports and the separate old-launcher exit127. Other runs remain preserved.
* The predecessor PV-FTZ package, SHA256
  `43ba5aff2a9b4b20f9741c40ad6618e3d0182d21140ac679ed6b9d10173fb23b`,
  passes two 1024-KV-token causal RTL tasks (128 tiles, mixed error
  4.90143848e-7), specifically a prefill-tail block and one-token decode.
  Its DeepSeek 1344-case replay passes (see `deepseek-pv-underflow.md`);
  its Qwen 1792-case replay also passes (mixed error 5.75202911e-5);
  its completed routed implementation fails setup at -2.425 ns
  (see `pv-ftz-routed-review.md`). Those numerical passes
  cannot be attributed to the new publication package.
* Before FTZ repair, DeepSeek case 672 failed because legitimate PV arithmetic
  underflow was rejected. The repaired case and focused unit tests pass; see
  `deepseek-pv-underflow.md`. Prior selected-head results and older complete
  Qwen replays are historical evidence, not acceptance of later packages.
* Both pinned real models have short and multi-block CPU protocol-emulation
  trajectories with matching generated tokens in the measured prompts. These
  have zero FPGA calls and do not establish general model quality
  (`multiblock-model-review.md`).
* The board runner supports explicit Qwen3/DeepSeek selection; 61 software tests
  and real-weight dry-run guards pass. No accepted standard-attention bitstream
  or actual standard-attention board/model run exists yet.

## Historical pre-board execution order (completed through bounded experimental board tests)

1. Finish the latest frozen all-head replays and verify final exit status, exact
   case counts and source hashes. Investigate any failures before changing RTL.
2. Finish latest full routing; inspect setup/hold/pulse, clock constraints,
   exceptions, CDC, route completion and DRC. If timing fails, use actual routed
   endpoints and per-cell/net delays to choose the next repair, then rerun the
   affected numerical/reset and physical checks in new output directories.
3. Export only a reviewed experimental image with exact source/config/checkpoint
   hashes. Programming remains operator-driven. Existing A150/IFETCH identity
   does not establish compatibility with this SA01 standard-attention design.
4. After actual new image/device confirmation, run attention numerical tests,
   then real-model teacher-forced and free generation with persistent transport,
   complete FPGA dispatch accounting and no fallback.
5. Complete G7 under the measurement protocol below. Preserve failures and
   original results; local commits only, no push.

## G7 measurement protocol (executed for frozen baseline and prepared-GQA candidate)

Freeze model/tokenizer/framework hashes, prompt token IDs, generation length,
CPU thread count, numeric policy, source and loaded image for each comparison.
Use CPU eager as a labelled reference; also report a CPU SDPA baseline only when
its semantics and dtype are explicitly matched. Native float32 versus FPGA
FP16-QK/FP32-V is a mixed-precision comparison, not identical arithmetic.

Run on an otherwise idle measurement host. First retain one cold request, then
three warm-up requests and at least ten measured requests per backend. Alternate
backend order across paired repetitions. Keep the model and FPGA session loaded,
but start each request with an empty model KV cache and fresh request state.
Do not silently retry failed FPGA requests or omit their failure records.

Record separate scopes:

* Model load and tokenization, separately from inference.
* Request wall time from tokenized input to final selected token, including
  sampling/host loop overhead. End-to-end generated tokens/s is generated token
  count divided by this wall time; do not divide by attention-only time.
* TTFT from the same request start to first selected token; inter-token latency
  for later tokens; distinguish prefill from decode.
* Per-layer attention preparation, upload, control submission, polling wait and
  download, plus dispatch/tile/byte counts. Polling wait is not hardware time.
* Hardware execution time only if a validated hardware counter is available;
  otherwise report null. Report medians and p95 with repeat count and raw data.

Teacher-forced runs compare identical token contexts and logits. Free-generation
runs measure the actual trajectory and retain token differences; matching short
outputs is not a general quality guarantee. An eight-token software smoke or
single run during synthesis cannot be substituted for these measurements.

## Llama dispatch coverage while pretrained access remains unavailable

`test_llama_dispatch.py` exercises the actual Transformers4.51.3 Llama attention
implementation through the same adapter/backend, using a deterministic random
model with32 Q heads,8 KV heads,d64 and2048 hidden size. Layer count(2),MLP(256)
and vocabulary(64) are reduced; this is explicitly **not** Llama-3.2-1B weights
or model-quality acceptance. A17-token prefill tail followed by two cached decode
steps completes512 software-emulated tiles across6 attention calls. Cache lengths
17/18/19 and generated argmax match the native fixture; logits pass the fixture's
FP16-conversion tolerance (rtol0.01,atol0.02). The board-accounting verifier rejects
these software execution labels. Test passed locally; no FPGA access occurred.

This closes an adapter dispatch test gap but does not close the target Llama
weight/access or pretrained FPGA inference requirement. Those remain explicit
in the current acceptance audit.
