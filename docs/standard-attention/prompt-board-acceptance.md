# Diverse-prompt board acceptance (in progress)

Frozen runtime cb5c4d3f, unchanged operator-loaded standard-attention image,151
xdma0/18:00.0. The16-run serial plan covers two pretrained models, four raw
completion prompts (narrative/arithmetic/Chinese/code), full and prefix schedules,
eight generated tokens per run. Each pair is independently checked locally against
saved native/teacher/free logits, runtime/MMIO source hashes, tokens and per-call
traffic. No software fallback, reset or programming is used.

| Model/prompt | Input→output tokens | Full→prefix tiles per FPGA trajectory | Max same-context logit absolute error | Independent review |
|---|---:|---:|---:|---|
| Qwen3 narrative |20→8|8064→7616|0.008964896202087402|Passed|

For the accepted narrative pair, all saved corresponding full/prefix logits are
exactly equal and all eight generated tokens match CPU. Each FPGA trajectory
has224 attention calls; upload132120576→124780544 bytes, download33030144 bytes
unchanged. Teacher-forced and free generation each execute a separate trajectory.
[Compressed evidence and audit](evidence/prefix-prompt-board-qwen3-narrative/audit.json).

Remaining pairs are pending board completion and independent review. These are
raw completion/numerical consistency checks, not a benchmark of instruction
following, arithmetic correctness, general language quality or repeated speed.
