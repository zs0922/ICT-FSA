# Standard causal-model attention development

[FSA / FSA+ 中文学习手册](../guide/FSA-and-FSA-plus.zh-CN.md)：19章解释原始设计、软硬件交互、提频与后端优化，并以当前证据区分历史与现状。[带目录的离线阅读版](../guide/FSA-and-FSA-plus.html)。

[MET1 设备阶段测量（独立实验分支）](../research/device-measurement-v1.md)：新计数 RTL、Python 读取及验收入口；旧 bit 不支持此扩展，板测状态见验收记录。

[研究边界与六篇相关工作精读（2026-12-01）](../research/README.md)：区分历史FSA、当前上游与SA01；本阶段只做研究判断，不改变硬件或既有结果。

[实验集成交付总结与范围](final-delivery-review.md)：计划内模型矩阵及EOS板测已完成，物理恢复边界明确保留。

[当前性能基线与指标口径（2026-11-24）](baseline-snapshot-20261124.md)。[Prefix 成对复现命令](prefix-reproduction.md)。

Current board-model entry: [pinned Qwen3 / DeepSeek experimental runner](pretrained-board-runner.md), with explicit device/image prerequisites and per-layer accounting. The experimental image now passes bounded actual attention and Qwen3/DeepSeek FPGA generation tests; see [board results](board-results-151.md). The [six-case baseline and A/B comparison](prepared-gqa-acceptance.md) completed; prepared-GQA is retained for further experimental work. [Six longer-context validations](context-extension.md) completed and were independently checked.
Branch: `codex/a150-standard-attention`. Base: `a9f17468` (A150 IFETCH work).
No existing bitstream, PE pipeline, source checkout, or board results are modified.
Pinned Qwen3 and DeepSeek now feed actual FPGA attention outputs back into model layers and greedy generation. The six frozen workloads match native CPU tokens across60 measured pairs per version; broader quality and recovery are not thereby accepted.

A [pinned DeepSeek software smoke](deepseek-pretrained-review.md) now also completes;
software history is separate from the newer actual board evidence.
[Multi-block real-model software measurements](multiblock-model-review.md) cover
56/57-token prefill plus eight generation steps for both pinned models.

Current host/source checkpoints are separate from the physical package below:

| Purpose | Pin | Evidence / status |
|---|---|---|
| Frozen model baseline | e1516238 | [Expanded baseline](expanded-baseline.md), six repeated workloads |
| Retained prepared-GQA host | 255c05b1 | [Matched A/B](prepared-gqa-acceptance.md); Both models’256/512/1024 contexts independently checked |
| Opt-in prefix + interruption fix | cb5c4d3f | [Eight attention and four model pairs pass](causal-prefix-proposal.md); [four repeated pairs accepted](prefix-performance-acceptance.md); [six longer prefix context pairs](context-extension.md) and [eight diverse-prompt board pairs](prompt-board-acceptance.md) independently accepted |
| Paired diverse-prompt software runner | 7d1ed122 | [Eight paired pretrained references](prompt-diversity.md), zero FPGA calls |

The [acceptance audit](acceptance-audit-current.md) and
[exception/reset coverage](exception-reset-coverage.md) distinguish normal-path
numerical passes, catchable Python interruption containment and unverified
physical fault recovery. Never update a running frozen runtime in place.

See [the milestone plan](PLAN.md) for the final goal, acceptance gates and current status.

The [clean-source generator audit](clean-source-generator-review.md) tracks removal
of the historical bootstrap JAR dependency: full assembly and byte-identical
core/board RTL regeneration now pass. This is not yet a portable release.

For future physical launches use the [frozen driver entry](pv-ftz-routed-review.md#prevent-live-driver-edits-from-corrupting-completion-status)
to prevent edits to a long-running Bash source from corrupting its completion status.

The [source-to-RTL reproduction guide](source-reproduction.md) gives explicit
checkout, dependencies, tool environments, assembly, generation, simulation and
frozen implementation commands. Each reproduction needs its own physical and numerical evidence.

Concrete staged-server commands: [151 board handoff](board-handoff-151.md).

## Current evidence and remaining acceptance

The current [PV bank-swap candidate](pv-bank-swap-review.md) removes the
whole-tile history copy by exchanging committed/work bank roles. Its frozen
package SHA256 is `f91a08048b77b3cb80e990ae33dea1c6dc8cbb936591f8a363c4fb45f30b2e49`.
All results below belong to this package; earlier candidates are separate history.

| Current gate | Result | Remaining limit |
|---|---|---|
| Unit, core, generated startup | Pass; source hashes independently checked | Digital tests do not certify analog CDC |
| Long context | 128 tiles, two consecutive tasks, KV length1024; pass | Prefill-tail plus decode, not full1024-query model prefill |
| DeepSeek captured inputs | All1344 cases pass; mixed error1.97532387e-5 | Not closed-loop FPGA model inference |
| Qwen captured inputs | All1792 cases pass; mixed error5.75202911e-5 | Captured-input replay, not model feedback |
| Whole-board routed timing | PFSulk exit0; setup WNS+0.012ns, hold+0.010ns, pulse0ns; zero failures | CDC/constraint review remains separate |
| Routed resources | LUT380924, FF133849, DSP514, RAMB36=60 | These are full-board resources, not just attention |
| CDC and constraints | [Actual checkpoint/source review](bank-swap-cdc-review.md) supports experimental bring-up | Vendor reset/calibration assumptions retained explicitly |
| Image and board model | Eight actual attention cases and six baseline/candidate model workloads complete | Short-prompt FPGA path is slower than CPU; broad quality/recovery remain open |

The preceding normalization-publication physical run completed with setup
WNS-1.305ns (hold/pulse pass); it is no longer a running acceptance candidate.
Both PV-prefetch predecessor model replays complete. The bank-swap design has its own complete captured replays and bounded physical review; remaining production gates cannot be inherited from earlier designs.
Old results and build trees remain preserved.

The [board runner](pretrained-board-runner.md) now provides optional paired
request measurements (`--benchmark-pairs 10 --benchmark-warmups 3`) with raw
CPU/FPGA samples and failure preservation. All six workloads completed ten measured pairs/backend for each version; six longer-context numerical checks also complete. It does not turn MMIO wait time into a
hardware cycle count or establish a speedup without measurement review.

Current host optimization: [prepared-GQA retention decision](prepared-gqa-acceptance.md); frozen measurement matrix: [expanded baseline](expanded-baseline.md); active work: [longer-context validation](context-extension.md).

Earlier checkpoints below are development history, not interchangeable accepted
releases. Numerical evidence applies only to the frozen RTL package that ran it.

| Area | Current evidence | Remaining work |
|---|---|---|
| Host backend and model adapter | Persistent XDMA transport, explicit conversion/error policy, GQA/cache dispatch; [model adapter review](transformers-adapter-review.md), [Qwen2 family audit](qwen2-adapter-review.md) | Actual standard-attention image and model-on-FPGA execution |
| Fixed pretrained model | [Pinned Qwen3 CPU/emulated prefill and decode](pretrained-comparison.md), matching four-token greedy trajectory | FPGA-produced attention fed back into model layers; broader quality/performance acceptance |
| Real Qwen operand replay | [1,792 all-head prefill/decode cases](qwen-all-heads-decode-review.md) pass for the softmax-only staged package | Latest arithmetic-pipeline package must independently pass; captured replay is not closed-loop model inference |
| Board interconnect | [Combined generated control/memory path](nm37-full-path-review.md), synthetic concurrent traffic and [startup checks](nm37-startup-path-review.md) | Vendor PCIe/HBM, CDC/constraints and physical/board acceptance |
| Arithmetic timing repair | [PV](pv-staged-review.md), [softmax internal stages](softmax-internal-pipeline-review.md), [normalization](normalize-pipeline-review.md), [score finalization](score-finalize-staged-review.md) have unit numerical/reset tests | Final routed timing and resource/performance comparison for the combined revision |
| Physical diagnosis | [Constrained component paths](arithmetic-path-diagnostic.md) identify additional failures after PV repair | No complete design is yet accepted at 150MHz; no standard-attention bitstream or board throughput claim |

The preceding combined candidate is generated at
`/tmp/fsa-package-all-arithmetic-staged-01` (bundle SHA256
`69f22db7cc836022675a2ea7b1234e100a95ce1af09cbb941701472781e21ae5`).
Package generation/lint, whole-core regression at
`/tmp/fsa-packaged-attention.w1KKU5`, and board elaboration/structural review at
`/tmp/fsa-nm37-attention-elaboration.rmoknm` pass. Full implementation is running
at `/tmp/fsa-nm37-standard-implementation.NRHb7C`. Selected real-Qwen replay
passes at `/tmp/fsa-captured-attention.iXwTml` (28 cases); the independent
1,792-case replay completes at `/tmp/fsa-captured-attention.dRl2Hm`
([archived evidence](evidence/all-arithmetic-all-heads/SHA256SUMS)).
The [1024-token KV recurrence test](long-context-review.md) and generated
startup/concurrent-memory regression also pass for this package. See
[combined pipeline review](score-finalize-staged-review.md) for scope and evidence. Do not reuse
old timing reports, old captured-input results or old bitstreams to certify it.

Reproduce the current RTL package and whole-core regression from this branch,
with the documented local tool environment loaded:

```bash
EXPERIMENT_ROOT=$(mktemp -d /tmp/fsa-standard-reproduce.XXXXXX)
PACKAGE="$EXPERIMENT_ROOT/package"
bash prototypes/standard_attention/package_attention.sh "$PACKAGE"
bash prototypes/standard_attention/run_packaged_attention.sh "$PACKAGE"
bash prototypes/standard_attention/run_nm37_elaboration.sh "$PACKAGE"
# Each runner prints a new result directory. Inspect its final result/logs.
# For the printed elaboration path:
# python3 prototypes/standard_attention/audit_nm37_elaboration.py /actual/elaboration/path
# bash prototypes/standard_attention/run_nm37_implementation.sh /actual/elaboration/path
```

These developer runners use local compiler/JAR/cache defaults; see
[physical bring-up](physical-bringup.md) before moving to another server. They
are not a self-contained source-bootstrap release. No command above programs a
board or proves numerical/model correctness merely by producing RTL. The
[pretrained board runner](pretrained-board-runner.md) requires an accepted image
and explicit device mapping before hardware execution.

## Target and honest support boundary

First target: Llama-3.2-1B attention semantics, batch 1, head dimension 64,
32 query heads / 8 KV heads. Qwen3-0.6B and DeepSeek-R1-Distill-Qwen-1.5B
need dimension 128. Actual downloaded model revision/config must be pinned
before model integration; these names are not evidence of model execution.

Projection, model-specific Q/K processing, RoPE, MLP, output projection,
LM head and sampling remain in the host framework. FSA will receive Q/K
AFTER the model's position transform. Reference inputs use BHLD layout.

## Source audit: cannot enable this by changing Python checks

* `generators/fsa/python/main.py:scaled_dot_product_attention` asserts `bc == d`.
* `generators/fsa/python/fsa/kernel.py:mx_load_stationary` requires the stationary
  tile's last dimension equal the physical array row count.
* `generators/fsa/src/main/scala/fsa/ExecutionPlan.scala` ATTN_SCORE schedule
  performs score MAC, comparator maximum update, subtraction and EXP2 in one
  scheduled sequence. Existing score accumulation flag concerns online
  softmax state across KV blocks, not arbitrary dimension-slice QK accumulation.
* `generators/fsa/src/main/scala/fsa/FSA.scala` builds AttentionScale with
  `attentionScale(SA_ROWS)`; `Accumulator.scala` also uses `attentionScale(rows)`.
  Changing just the host scale argument leaves these hardware constants wrong.
* Existing Python backend rejects causal/mask and dimension != 16 deliberately.

Therefore, eight independent d16 attention calls cannot implement d128
attention. The full dot product must be accumulated BEFORE maximum/softmax.
Likewise, masking output after softmax is incorrect.

## Implemented CPU semantic oracle

`examples/standard_attention/reference.py` explicitly runs on CPU and is NOT a
backend fallback. Supports GQA grouping, finite floating inputs, absolute query
positions, prefix KV valid lengths, d16/d64/d128 and nonmultiple sequence lengths.
All-masked rows explicitly return zeros. Its FP32 arithmetic is a semantic
oracle, not a bit-accurate replacement for PyEasyFloat.

`require_current_fpga_support` is an explicit refusal gate for the unimplemented
standard multihead adapter. It must never be represented as hardware support.

Run with an existing Python environment containing PyTorch (no Vivado needed):

```bash
python examples/standard_attention/test_reference.py
```

Validated with Python environment from the earlier LLM backend, Torch 2.6.0+cu124,
CPU only: five unittest methods pass, including 27 shape/GQA/position combinations
against PyTorch SDPA using an EXPLICIT position mask. Also tests future-token
invariance, padded/empty keys, decode accessing full history and FPGA rejection.
No timing or hardware correctness claim follows from these software tests.

## Next hardware design and acceptance gates

1. Define score accumulation storage and instructions: clear/start, accumulate
   dimension slices, finalize score. Retain score tile until all d/16 slices
   complete; update row maximum only after completion. Audit accumulator port
   conflicts and scratchpad capacity before choosing PE vs accRAM storage.
2. Provide dimension-dependent scaling in BOTH score and online rescale paths;
   keep existing d16 mode and its regression behavior intact.
3. Add score validity by absolute Q/K positions before max/EXP2. Entire future
   tiles may be skipped; diagonal/tail elements must be excluded individually.
   Explicitly handle empty rows without -inf minus -inf causing NaNs.
4. Validate d64 then d128 with RTL simulation, PyEasyFloat arithmetic reference
   extensions and SDPA semantic checks. Test odd lengths, chunked prefill,
   Qlen=1 decode, repeated tasks and mask boundaries before full implementation.
5. Add multihead dispatch/GQA mapping and persistent per-layer KV allocations;
   upload full KV first only as an explicitly slow correctness mode. Next add
   append-only resident KV and batched descriptors.
6. Pin model + framework revision; compare one layer, prefill logits, then
   generation. Record actual FPGA calls, fallbacks=0, transfer bytes, API time,
   hardware time, TTFT and decode latency. Keep CPU-reference timing separate.

No automatic board programming. A new image requires full regression and routed
implementation; do not reuse the old IFETCH timing/bitstream as new RTL evidence.

## Second checkpoint

See [datapath proposal and standalone tests](datapath.md). Added tiled online
attention specification and a separately simulated position-mask RTL prototype.
These validate building blocks; no production RTL path or real model is enabled.


## Integrated parallel checkpoint

- [Array integration audit](array-integration.md): capture before CMP precision
  conversion; lane/query and beat/key mapping now passes direct-drive real mesh tests.
- [KV adapter semantics](model-adapter.md): seven CPU-only cache tests, including
  computation failure atomicity and FP16/BF16 conversion checks.
- [Real EasyFloat accumulation](../../prototypes/standard_attention/REAL_ADDER.md):
  actual RTL additions, not a C++ arithmetic response stub.
- Synthetic QKV tests use all three target model head configurations (nine shape
  cases); no weights, tokenizer or actual language model ran.

Integrator independently ran both `run_tests.sh` and `run_real_adder.sh` successfully.
Selected logs and hashes are retained in [acceptance evidence](evidence/parallel-acceptance/manifest.json).
The connected mesh/capture checkpoint below establishes the direct-drive dot
chain. The controller/scratchpad checkpoint below verifies dot-only issue and completion
in a connected harness. Production frontend integration and masked finalization
remain outstanding.


## Real mesh checkpoint

See [mesh verification](../../prototypes/standard_attention/MESH_PROBE.md) and
[review checklist](mesh-review-checklist.md). Probe is opt-in at elaboration and
disabled in existing builds. Direct-drive tests use actual current PE/CMP/mesh
RTL; no controller, SRAM or full attention operation is simulated by that harness.
`score_lane_mask.sv` separately validates the lane=query mask layout, including
decode absolute positions; it is not yet connected to score finalization.

## Connected d64/d128 dot-product checkpoint

[Real mesh → FP32 accumulation](../../prototypes/standard_attention/MESH_CAPTURE.md)
now passes a complete source rebuild and independent integrator rerun. Seven
16×16 score tiles cover d16/d64/d128 with 1,792 final words, including precision,
ordered rounding, per-boundary token counts, backpressure and reset/reuse checks.
The PE pipeline is unchanged. The prototype connects actual current-source PE
arithmetic to score capture and actual FP32 adders; C++ provides operands and an
independent scoreboard, not substitute arithmetic responses.

See [review contract](mesh-capture-review.md) and
[accepted logs and hashes](evidence/mesh-capture-checkpoint/manifest.json).
This is sliced QK dot-product verification, not full attention: production
controller/SRAM integration, scale/mask/softmax/PV, timing closure, new bitstream
and standard-model execution remain outstanding. In particular, fixed timer
completion must not retire a new score task before its FP32 responses complete.

## Controller/scratchpad checkpoint

[Controller score path](../../prototypes/standard_attention/CONTROLLER_SCORE.md)
connects actual MatrixEngineController, synchronous BankedSRAM, InputDelayer,
post-delayer register, mesh and FP32 score accumulation. The frozen integrator run
passes 60 commands, 960 reads, 15,360 SRAM-data and 15,360 PE-wavefront checks,
7,680 raw/aligned scores at each boundary, and 1,792 final score words.
It also proves admission is blocked without capture credit and task ownership
survives controller-idle periods while final arithmetic is pending.

The prototype-only dot function does not modify production ISA/default plans.
Full-row preload, stride=1 and startup reset are tested; production narrow DMA,
semaphore dependencies, frontend decoding and runtime reset are not. See
[review](controller-score-review.md) and
[acceptance evidence](evidence/controller-score-checkpoint/manifest.json).
Masked score finalization is now connected in the checkpoint below.
Probability/value accumulation and production frontend integration remain pending. No full attention, real model, new timing closure or bitstream is
claimed by this checkpoint.

## Score scaling, mask and tile maximum checkpoint

[Score finalization contract](../../prototypes/standard_attention/SCORE_FINALIZE_CONTRACT.md)
defines a separately verified RTL stage using real FP32 EasyFloat FMA for
`score / sqrt(head_dim)`, descriptor-latched absolute causal/padding masks, and
per-query tile maxima. Masked elements never enter the maximum; empty rows carry
an explicit invalid maximum and safe zero payload. Supported dimensions are
16/64/128. Invalid descriptors/numeric inputs fault explicitly; no software
fallback occurs. The numerical domain and conservative tiny-value guard are
explicitly documented.

The frozen source run passed 92 tiles, 23,552 output words and 15 invalid-transaction
checks. See [review](score-finalize-review.md) and
[evidence](evidence/score-finalize-checkpoint/manifest.json). The subsequent checkpoint below connects this stage to the controller/dot chain.
Online max/exp/denominator and PV remain pending. The earlier EXP2 path expects `log2(e)/sqrt(d)`;
this stage outputs natural-softmax scores, so conversion must be explicit and
must not apply attention scaling a second time. No complete softmax, full
attention, model run, timing closure or new bitstream is claimed here.


## Integrated controller → scale/mask/tile maximum checkpoint

[Reproduction and interface](../../prototypes/standard_attention/CONTROLLER_FINALIZE.md)
now connects real SRAM/controller/PE scores, FP32 dimension-slice accumulation,
scale-once, absolute causal/padding mask and per-query tile maxima. The frozen
root run passes 23 tiles across d16/d64/d128, 5,888 final score words, descriptor
mutation, consumer backpressure and four invalid descriptor cases. Task ownership
survives the handoff from dot capture until final output acceptance. PE depth is
unchanged; no existing image is modified.

See [review](controller-finalize-review.md) and
[evidence](evidence/controller-finalize-checkpoint/manifest.json). Next implement
online softmax state across key tiles, exponentiation/denominator and PV, then
production frontend/full-attention regression. This remains a prototype simulation,
not a completed standard attention accelerator or model/board validation.


## Online softmax statistics and accuracy checkpoint

[Standalone reproduction](../../prototypes/standard_attention/ONLINE_SOFTMAX.md)
maintains query-row maximum and denominator across key tiles and outputs
unnormalized weights plus the alpha factor needed to rescale a future PV
numerator. It explicitly handles empty rows and commits history only after all
outputs are consumed. The following checkpoint connects this stage to the controller chain.

Same-source 8/64-piece EasyFloat EXP2 comparisons pass 138 tiles, 35,328 weights
and 11 rejected transactions each. A continuous 64-key-tile fixture exposed
1.93% denominator drift with eight pieces; 64 pieces reduces the measured drift
to 0.01395%, with exact agreement against the independently computed PWL/state
oracle. The prototype defaults to 64 pieces; production PE is unchanged.
See [review and limits](online-softmax-review.md) and
[evidence](evidence/online-softmax-checkpoint/manifest.json).

At this checkpoint, connection to score finalization, PV and final
normalization remained pending (see later checkpoints below). No complete attention/model, timing or new bitstream is claimed.


## Connected controller → online statistics checkpoint

[Reproduction and interfaces](../../prototypes/standard_attention/CONTROLLER_ONLINE.md)
now connect real SRAM/PE scores through dimension slices, scale/mask and online
64-piece EXP2/denominator. Fixed-Q consecutive K tiles exercise retained state;
head dimensions 16/64/128, padding, causal empty tiles, decode offsets and fresh
context reuse are covered. The integrated test checks 114 tiles and 29,184 output
weights with independently computed arithmetic. This runner deliberately accepts
only 64 pieces; the standalone runner retains the 8/64 accuracy comparison.

Fresh/continuation descriptors prevent accidental query-range or dimension changes
and skipped/replayed key bases. Hardware does not compare actual Q contents or
layer/head IDs, so callers must start fresh when those change. The outer job stays
busy until final weight consumption, not merely score transfer.

See [review and evidence](controller-online-review.md). This earlier checkpoint
did not consume V or produce complete attention outputs. Subsequent checkpoints
below add those stages; it did not establish model or board support.


## Standalone PV and final normalization checkpoint

[PV and normalization](pv-normalize-review.md) now have independent current-source
RTL acceptance: 97 PV tiles / 41,984 bitwise-checked values and 120 normalization
jobs / 133,120 values. PV preserves FP32 numerator state across 64 key tiles and
supports value dimensions 16/64/128. Normalization has maximum measured scaled
error 1.47887e-7 against CPU division. An optional reciprocal initial value fixes
the near-two mantissa convergence corner while preserving the legacy default.

At that standalone checkpoint, connection to the controller/online-statistics
path remained pending. See the connected checkpoint below. No real-model, board
timing, or new bitstream result is claimed.
See [commands and interface contract](../../prototypes/standard_attention/PV_NORMALIZE.md).


## Connected complete query-block attention checkpoint

The [connected prototype](controller-attention-review.md) now produces final
attention outputs through actual controller/SRAM/PE scores, online softmax, FP32
PV and normalization. Independent frozen-source acceptance passes **101 key tiles
and 27 complete attention tasks**, with **24,832 accepted output values**. The
maximum true-exp mixed output error is **2.57985208e-5** on the documented fixtures.
Tests include causal/padding/empty KV, head dimensions 16/64/128, a 64-key-tile
stream, fault containment and reset recovery. Discarded partial outputs are
counted separately from successful tasks.

[Reproduction and interface](../../prototypes/standard_attention/CONTROLLER_ATTENTION.md).
In that checkpoint V entered through an external simulation stream. Production V memory access,
command frontend, host integration, full accelerator simulation, real models and
physical/board validation remain pending. G2 production integration and G3–G7 are
not marked complete by this prototype.


## AXI memory-fed attention checkpoint

The [memory-fed prototype](memory-attention-review.md) replaces the external V
stream with a validated AXI reader. Independent frozen-source acceptance passes
**102 completed key tiles / 28 final attention tasks**, including **25,088 final
values from successful jobs**. All V bytes come from a 256-bit behavioral memory
interface. Maximum mixed error against true-exp over the same FP32 scores remains
**2.57985208e-5**. Separate 64/256/512-bit reader tests each pass 19 jobs and ten
rejection cases; CPU packing tests cover 21 shape combinations.

Invalid compute descriptors now issue no memory reads. Faults retain ownership;
outstanding AXI transactions drain before local reset. See
[reproduction](../../prototypes/standard_attention/MEMORY_CONTROLLER_ATTENTION.md),
[production wiring audit](production-integration-audit.md) and
[frozen evidence](evidence/memory-attention-checkpoint/manifest.json).

This is a simulated memory path, not board HBM validation. Production command
frontend, Q/K memory loading, shared-crossbar integration, output DMA and full
accelerator regression remain pending. No new bitstream or real-model result is
claimed, and the PE pipeline and existing board designs remain unchanged.


## AXI output writeback checkpoint

The isolated output writer adds full-tile buffering and 256-bit AW/W/B transport.
AW and W progress independently, bursts split at 4KiB, and completion waits for
the final successful B response. Errors invalidate the whole output allocation;
earlier writes cannot be rolled back. The PE and legacy production path are unchanged.

See [reproduction](../../prototypes/standard_attention/OUTPUT_WRITEBACK.md),
[stream/layout/completion contract](output-writeback-contract.md) and
[acceptance review](output-writeback-review.md). CPU decoding preserves the full
16-query layout and requires explicit successful job completion from its caller.

This writer is independently tested, not yet connected to the memory-fed attention
stream. Combined numerical readback, job frontend, production crossbar and physical
implementation remain pending. There is no new board result or bitstream.


## Attention memory writeback integration checkpoint

The new wrapper connects the real memory-fed attention output to the AXI writer.
Intermediate KV tiles update history without writes. Final-tile completion waits
for both computation and the last successful write acknowledgement; a failed B
response invalidates the entire output even if every data beat was transmitted.

See [independent acceptance](writeback-integration-review.md),
[completion/error contract](writeback-integration-contract.md) and
[reproduction](../../prototypes/standard_attention/WRITEBACK_CONTROLLER_ATTENTION.md).
Independent frozen-source acceptance passes **106 KV tiles, 32 successful jobs
and 26,112 successful output words**, plus 17 rejection cases. The test compares
actual W traffic and reconstructed memory against an independent arithmetic oracle,
with a separate Python readback-layout check. Maximum true-exp mixed error is
**2.59933216e-5** on these fixtures.

Q/K preload and commands remain testbench-driven. The memory slaves are behavioral;
production descriptors, Q/K DMA, shared AXI routing, full accelerator regression
and physical implementation remain pending. This is not a new board image or a
real-model run. Existing PE depth, board builds and results are unchanged.


## Q/K memory loader checkpoint

The standalone Q/K loader now reads packed FP16 slices over AXI256 and emits
full scratchpad rows after validating the complete tile. Independent acceptance
passes **20 loads / 42,496 FP16 values and 10 rejection cases**. Actual write-sink
bytes match the host packer exactly; CPU tests cover all dimensions and empty,
partial and noncontiguous tiles. No implicit FP16 conversion is performed.

See [acceptance](qk-fetch-review.md),
[packing/reproduction](../../prototypes/standard_attention/QK_FETCH.md) and
[descriptor/dispatch contract](descriptor-dispatch-contract.md).
Q/K preload must finish before compute begin. Autonomous LOAD/reserve/DOT issue,
complete descriptor/context checks and actual BankedSRAM integration are next;
this component does not yet replace the complete-attention testbench loader.
Production MMIO/shared AXI, physical implementation and real-model execution
remain pending. No board results or existing builds were modified.


## Autonomous descriptor checkpoint

The new isolated top connects Q/K memory loading to real scratchpad and owns
LOAD/reserve/DOT handshakes. A descriptor is validated before any memory traffic;
Q/K preload completes before compute starts, and final completion waits for
output write acknowledgement. Python `TileDescriptor` applies the same bounds
and continuation rules.

See [reproduction](../../prototypes/standard_attention/AUTONOMOUS_ATTENTION.md),
[contract and source review](autonomous-contract.md), and
[independent acceptance](autonomous-review.md).

This replaces manual testbench preload/command injection. It is not yet the
production frontend: separate simulated AXI ports, shared board routing/MMIO,
host allocation lifetime and full model/physical validation remain separate gates.
No bitstream or board performance is claimed.


## Shared attention read-port checkpoint

Q/K and V now connect through an explicit two-owner router to one AXI256 read
interface in the isolated attention wrapper. Production DMA/IFETCH are unchanged.
Each owner has at most one outstanding burst; response IDs select the owning
reader, and a held AR remains committed across faults. A routing fault suppresses
new descriptors and successful completion in the same cycle it is detected.

See [reproduction](../../prototypes/standard_attention/SHARED_READ.md),
[contract/source review](shared-read-contract.md) and
[independent acceptance](shared-read-review.md). The full attention test retains
real SRAM/PE and numerical checks; a separate router test exercises concurrency
that the current sequential Q/K-then-V scheduler does not create. A compute-stub
test checks fault-versus-completion priority without claiming arithmetic coverage.

The next gate is actual board master allocation/ID remapping and MMIO completion
integration, followed by legacy regression and implementation. This prototype
adds no board measurement, real-model result or bitstream.


## SA01 control mailbox checkpoint

An AXI-Lite32 mailbox now snapshots a 26-word descriptor on START and records
completion identity/errors. It rejects modification while pending/active or before
completion ACK; ACK cannot clear sticky errors. Independent AXI-Lite testing and
Python packing/client tests pass, including actual RTL snapshot byte comparison.

See [reproduction](../../prototypes/standard_attention/MMIO_CONTROL.md),
[register/ownership contract](mmio-contract.md) and [acceptance](mmio-review.md).
A wrapper connects control to the real shared-read attention core and passes
structural lint; subsequent execution through AXI-Lite is recorded below.
No production BAR address or XDMA transport is assumed. Board diplomacy/reset
integration, complete runtime regression and physical implementation remain pending.

## Real MMIO attention runtime

Frozen-source integration acceptance now passes 29 KV tiles / 17 final jobs
through actual AXI-Lite submission, real Q/K/V memory reads and output writes.
Supported-dimension fixtures include masks, padding, continuation and error recovery.
The first captured tile independently passes direct FP64 true-exp attention.

See [commands](../../prototypes/standard_attention/MMIO_RUNTIME.md),
[acceptance and limits](mmio-runtime-review.md), and
[next board integration plan](board-embedding-plan.md). No production board
integration, full-model execution, physical result or new bitstream is claimed.

## Guarded board-facing prototype

A separate real-core wrapper adds fixed physical-memory range checks before
dispatch, automatic 96-cycle startup flush, and local AXI write-response ID
ownership. Existing production configurations and the earlier top are unchanged.
Faults prevent new tasks and successful completion, without cancelling offered
AXI requests or pretending partial writes can be undone.

See [commands](../../prototypes/standard_attention/GUARDED_MMIO.md),
[contract](board-guard-contract.md) and [acceptance](board-guard-review.md).
Full-page control decoding, diplomacy/ID mapping, NM37 clock/reset integration,
implementation and actual board/model validation remain pending.

## Full-address control bridge

A new isolated AXI32-subset bridge decodes the entire 64-bit address before
converting to the local SA01 page offset. It preserves response IDs, validates
single-word writes before committing them, returns correctly sized error reads
and drains rejected writes by their declared lengths. WLAST framing errors lock
new writes until coordinated reset rather than allowing late data to become START.

The connected wrapper runs real attention through this full-address interface.
See [commands](../../prototypes/standard_attention/CONTROL_BRIDGE.md),
[contract](control-bridge-contract.md), and [acceptance](control-bridge-review.md).
This remains isolated simulation; production diplomacy wiring, clock/reset/CDC
and physical implementation are still required.

## Historical checkpoint: NM37 source integration

`StandardAttentionNM37Config` now selects the standard core instead of legacy
FSA, attaches its independent memory master to the existing HBM xbar, and keeps
all 32 control-address bits from XDMA to the page decoder. Default legacy remains
selectable without packaged RTL. Generated structure contains exactly one 16×16
standard PE array; packaged real-attention numerical regression passes.

See [experimental commands](../../prototypes/standard_attention/NM37_INTEGRATION.md),
[contract](nm37-integration-contract.md), and [acceptance](nm37-integration-review.md).
This is source/elaboration integration, not completed production-interconnect
simulation, place-and-route, a new bitstream or model execution.

### Pre-publication checkpoint: PV intermediate FTZ

The full DeepSeek replay exposed a legitimate tiny-product underflow on original
case 672, rejected by the earlier PV guard. The repair explicitly permits signed
FTZ for PV FMA intermediate results while retaining overflow and invalid-input
checks. Unit/reset tests, the real failing case, and full-core regression pass.
See [diagnosis and acceptance](deepseek-pv-underflow.md). Pre-publication package SHA256:
`43ba5aff2a9b4b20f9741c40ad6618e3d0182d21140ac679ed6b9d10173fb23b`.
Full Qwen/DeepSeek replay and fresh physical acceptance remain pending. Older
physical runs use the pre-repair guard and do not certify this candidate.

User-provided [Llama Instruct acceptance](llama-instruct-acceptance.md) is tracked separately from the original base-model target.

Concrete commands: [Llama Instruct reproduction](llama-instruct-reproduction.md).

[Llama repeated performance](llama-instruct-performance.md):both32/128-token pairs independently accepted; FPGA remains slower than CPU.

[Llama finite numerical extension](llama-extension-results.md): both16-output decode/chat
pairs and256/512/1024-input pairs independently accepted. All five planned
fixed-token pairs pass independent source/logit/traffic audits. This is
numerical coverage, not repeated long-context performance acceptance.

[EOS-aware generate client](standard-generate-review.md) passes real-weight Llama
software and actual FPGA full/prefix EOS stopping at token8, with independent
source/reference/logit/per-head traffic audits. One chat prompt is accepted;
broad quality and physical fault recovery remain unverified.
