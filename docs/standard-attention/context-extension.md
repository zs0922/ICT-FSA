# Planned longer-context board validation

Status: **planned, not executed**. The current six-case candidate performance
matrix owns the board. This plan must run only after that matrix ends and its
numerical/accounting evidence is reviewed; no concurrent test, retry or reset.

`plan_context_extension.py` ran against the actual pinned tokenizers on151 and
saved exact prompts/token IDs/commands without loading models or opening devices.
[Manifest](evidence/context-extension-plan01/plan.json) preserves all commands.
The same frozen255c05b1 runtime and unchanged standard-attention image are used.

Both real pretrained models will use256,512 and1024 input tokens, with four
fixed greedy outputs. Each case runs native CPU, FPGA teacher-forced and FPGA
free trajectories. These are context/numerical checks, not10-pair throughput
benchmarks or broad language-quality evaluation. Synthetic input is explicitly
retained so its limitations remain visible.

| Model | Input tokens | Tiles per FPGA trajectory | Upload GiB per FPGA trajectory |
|---|---:|---:|---:|
| qwen3 | 256 | 137,536 | 2.099 |
| qwen3 | 512 | 503,104 | 7.677 |
| qwen3 | 1024 | 1,922,368 | 29.333 |
| deepseek-qwen | 256 | 103,152 | 1.574 |
| deepseek-qwen | 512 | 377,328 | 5.758 |
| deepseek-qwen | 1024 | 1,441,776 | 22.000 |

Teacher-forced and free trajectories double these FPGA tile/upload totals.
Current scheduling visits the full prefill tile grid, including causally masked
future tiles; K/V uploads repeat per query head. These are traffic estimates,
not persistent cache sizes or promised runtimes. The estimator matches actual
counts/bytes for every request in the two completed Qwen A/B cases.

For each case require complete112 attention calls per FPGA trajectory, all
expected tiles completed, finite saved logits and independent recomputation of
same-context error. Review token divergence explicitly; do not silently accept
it or execute the next case on a failed session. Preserve saved logits, calls,
provenance and all logs. Four generated tokens exercise cache growth but cannot
prove extended free-generation quality. Physical fault recovery remains a
separate unmet requirement; this plan does not reset or reprogram the board.
