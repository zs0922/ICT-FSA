# Causal-prefix repeated board acceptance

Decision: retain the opt-in `causal_prefix=True` schedule for further experimental context/prompt validation. Default remains full grid; neither broad model quality nor physical recovery is closed. Runtime source cb5c4d3f and the operator-confirmed standard-attention A150/APB100 image remain unchanged.

Each mode/workload has a session-cold pair, three warmup pairs, ten measured CPU/FPGA pairs, then saved native/teacher/free logit trajectories. All four pairs were recomputed locally from raw records, matched to remote reports, and checked against source/MMIO hashes. All measured CPU/FPGA tokens match; saved full/prefix logits are exactly equal.

| Model | Input→output | Request P50 full→prefix s | TTFT P50 full→prefix s | Generated tokens/s full→prefix | Request speedup | CPU median full/prefix |
|---|---:|---:|---:|---:|---:|---:|
|qwen3|32→4|5.587→5.221|2.177→1.856|0.699→0.760|1.070x|1.042|
|qwen3|128→4|27.066→20.437|19.074→12.089|0.142→0.190|1.324x|0.992|
|deepseek-qwen|32→4|6.244→5.968|3.080→2.934|0.650→0.663|1.046x|0.994|
|deepseek-qwen|128→4|24.073→17.987|17.130→11.296|0.163→0.218|1.338x|0.926|

Skipping entirely masked future KV tiles reduces128-input per-trajectory tiles from40768→28224 for Qwen and30576→21168 for DeepSeek. No PE, arithmetic pipeline, clock, DMA payload per tile or bitstream changed. Decode still processes all visible cached keys.

Request P50 improves1.046–1.338x; TTFT1.050–1.578x. CPU session ratios0.926–1.042 show drift, especially DeepSeek128. These are sequential A/B observations, not proof that every percentage point is caused by the scheduler. FPGA full-model inference remains slower than native CPU in all four cases. Ten samples give descriptive percentiles, not tail-SLA estimates.

Throughput is total generated tokens / total measured request duration, including prefill. TTFT/request exclude model load, tokenization, queues and text decoding. CPU eager FP32 and FPGA FP16-QK/FP32-V FTZ are explicit different numerical policies. No hardware-cycle or bubble metric is inferred from polling.

[Exact summary CSV](evidence/prefix-benchmark-complete01/summary.csv) and [JSON](evidence/prefix-benchmark-complete01/summary.json) index the results. Per-case directories `evidence/prefix-benchmark-{model}-in{32,128}` retain compressed raw samples, provenance, calls, summaries and saved-logit hashes; full logits remain in the separate frozen151 runtime and local copied results.

Next: execute the frozen256/512/1024 same-source context pairs serially, then diverse prompts. Preserve every failure and do not reset/retry automatically. Llama pretrained access and physical coordinated recovery remain outstanding.
