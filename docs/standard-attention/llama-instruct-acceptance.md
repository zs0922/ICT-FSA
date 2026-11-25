# Llama-3.2-1B-Instruct acceptance

User-provided alternative to the originally planned Llama base model. It is not
the same checkpoint; earlier Qwen/DeepSeek acceptance does not cover this model.

- Repository: `meta-llama/Llama-3.2-1B-Instruct`.
- Snapshot: `9213176726f574b556790deb65791e0c5aa438b6`.
- Source on 151: `/home/zhangsi/ICT-FSA/model-snapshots/Llama-3.2-1B/models--meta-llama--Llama-3.2-1B-Instruct/snapshots/9213176726f574b556790deb65791e0c5aa438b6`.
- 16 layers, 32 query heads, 8 KV heads, head dimension 64, hidden size 2048.
- All immediate snapshot files SHA256 pinned in
  `examples/standard_attention/llama_instruct_snapshot.json`; weights stay on 151.
- Float32 CPU reference and explicit FP16 Q/K, FP32 V, subnormal flush backend
  policy; model retains RoPE, projections, MLP, normalization and KV cache.
- First gate uses raw completion, not a chat template. It is a dispatch and
  numerical test, not an instruction-following quality evaluation.

Status: reduced random-weight Llama dispatch fixture passed; actual pretrained
software validation is next. No pretrained FPGA or performance pass claimed.
The legacy context/prefix budget tools assume 28 layers and d128 and must not
be used to accept this d64, 16-layer model until generalized and tested.
Old runtime directories, bitstreams and results remain unchanged.

## First actual pretrained acceptance (2026-11-25)

Frozen source `cd1b5753`, runtime on 151:
`/home/zhangsi/ICT-FSA/standard-attention-runtime-cd1b5753`.
Software result `software-raw-out4-attempt01`; board result
`board-raw-out4-attempt01`. Both use raw prompt `The capital of France is`,
6 input tokens including BOS, 4 generated tokens, 4 CPU threads.

CPU, emulation and actual FPGA teacher-forced/free trajectories select
`[12366, 13, 578, 469]` (` Paris. The E`). Software maximum logit error
0.00426960; FPGA maximum logit error 0.00521660. Saved finite logits, argmax,
source hashes, actual XDMA execution and exact traffic independently checked.
Each FPGA trajectory: 64 layer calls, 2048 submitted/completed tiles,
16,777,216 upload bytes and 8,388,608 download bytes.

Single-run CPU request 1.36804s (TTFT 0.54954s, 2.92389 tokens/s); FPGA free
request 3.71161s (TTFT 1.60306s, 1.07770 tokens/s). These exclude model
loading/tokenization and are not repeated performance acceptance. No hardware
cycle counter or bubble measurement is available from this run.

[Archived evidence](evidence/llama-instruct-first01/audit.json) includes compressed
summaries/provenance/calls and logits hashes. Raw tensors remain on 151.
The existing generic saved-result audit requires repeated benchmark evidence
and rejected this single run as measurement incomplete; the independent
first-case audit covers numerical/participation evidence only.

Next: correct model-specific traffic budgets, full/prefix paired Llama cases,
longer contexts, chat-template cases and repeated CPU/FPGA measurements.
Instruction-following quality and physical fault recovery remain unverified.

## Paired scheduler and context extension

Checker change `d7c7aa3f` computes explicit 16-layer, d64 budgets; three
focused tests pass, including earlier Qwen fixture/corruption checks. The first
6-input/4-output FPGA full/prefix pair passes independent saved-tensor and exact
traffic review: all corresponding logits are bitwise equal. Both have 2048
tiles because this input fits one query tile; no traffic improvement claimed.
[Paired evidence](evidence/llama-instruct-prefix-first01/comparison.json).

Four serialized 32/128-input, 4-output board runs have been launched under
`standard-attention-runtime-cd1b5753/context32-128-driver.py`. The driver stops
on command failure or token disagreement. They remain pending independent
review; launch is not acceptance. Frozen driver is archived with paired evidence.
