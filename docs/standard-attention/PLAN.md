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
| G2 | Production datapath | Score extraction before CMP conversion, partial accumulation, finalize, mask, value slices, matching scale paths | Connected controller/dot/scale/mask/tile-max and standalone online max/EXP2/denominator pass; online integration, frontend, PV and normalization pending |
| G3 | Full accelerator simulation | d16 legacy regression and d64/d128 masked tests, prefill/decode, repeated jobs; bit-accurate arithmetic oracle | Not started |
| G4 | Routed board implementation | New source/JAR provenance, full setup/hold checks, resource comparison, exported image hashes | Not started |
| G5 | Board attention | Loaded image/device confirmation, reference checks, task counters, transfer/API/hardware times | Not started for standard attention |
| G6 | Real model integration | Single-layer outputs then prefill logits then generation; explicit FPGA call accounting and no hidden fallback | KV semantic adapter tests pass; no model downloaded/run |
| G7 | Fair performance report | Same inputs and dtype policy, CPU baseline, cold/warm calls, TTFT, decode per-token time, end-to-end generated tokens/s | Not started |

G2 cannot be marked passed by standalone SystemVerilog prototypes. G6 cannot be
marked passed by random QKV or a CPU-only KV adapter. Physical acceptance and
loaded-board identity cannot be inherited from the old d16 IFETCH image.

## Parallel ownership for this iteration

* RTL agent: standalone cross-tile online max/EXP2/denominator, output alpha
  for future PV, history commit on retirement; leave PE pipeline unchanged.
* Test agent: independent PWL arithmetic and true-exp recurrence oracles,
  64-tile rescaling drift, empty history, invalid inputs, backpressure/reset.
* Review agent: audit scale conversion, empty-state recurrence, EXP2 approximation
  bounds, paired 8/64-piece configuration and untested production boundaries.
* Integrator: freeze sources, rerun from current source, archive evidence and
  make local commits. No push or board programming.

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
