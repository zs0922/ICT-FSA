# Fixed-weight multi-block software-model measurement

The same longer plain-text prompt is supplied to the locked Qwen3 and DeepSeek
models, followed by eight greedy generation steps, four CPU threads and the
existing float32 model / FP16-QK FP32-V FTZ policy. The prompt is recorded exactly
in each provenance/summary. It was selected before the runs; no outputs, tolerance
or prompts were adjusted after observing results. No chat template is applied;
this is a dispatch/numerical smoke, not an instruction-following quality score.

| Measurement | Qwen3-0.6B | DeepSeek-R1-Distill-Qwen-1.5B |
|---|---:|---:|
| Prompt tokens | 56 | 57 |
| Greedy generation steps | 8 | 8 |
| Attention dispatches per emulated trajectory | 224 | 224 |
| Completed tiles per emulated trajectory | 19712 | 14784 |
| Maximum same-context absolute logit difference | 0.00995851 | 0.02884483 |
| Native vs teacher argmax agreements | 8/8 | 8/8 |
| Native vs free generated token agreements | 8/8 | 8/8 |
| FPGA calls | 0 | 0 |

Both teacher-forced and free trajectories use their own model KV cache. Calls
include query lengths 56/1 or 57/1: prefill crosses four 16-query and four 16-key
blocks with partial tails; decode uses the retained longer context. The different
tile totals follow 16 versus 12 query heads. All records explicitly identify
software protocol emulation. This tests the actual model's adapter and host
scheduler; it does not test physical hardware or substitute for true RTL PWL
arithmetic. Logit differences are measurements, not newly defined pass thresholds.
Matching eight tokens does not establish general quality, long-context accuracy
or FPGA speedup. Timings are single runs under other active workloads, not fair
performance results.

Results: `/tmp/fsa-qwen3-long-prompt01`, `/tmp/fsa-deepseek-long-prompt01`.
Evidence: `evidence/qwen3-multiblock-software`,
`evidence/deepseek-multiblock-software` (full calls/logits compressed and hashed).
Use `run_pretrained_emulation.py --model qwen3|deepseek-qwen --new-tokens 8`
with the respective pinned snapshot, a new output directory and the exact prompt
from summary.json to reproduce. Existing short-prompt, RTL and board scopes
remain distinct.
