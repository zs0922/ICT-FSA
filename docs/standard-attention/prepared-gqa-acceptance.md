# Prepared-GQA host optimization: six-case acceptance

Decision: retain source255c05b1 for the next experimental model/context stage.
The unchanged standard-attention image was used for both frozen baselinee1516238
and candidate255c05b1. All six workloads completed10 measured CPU/FPGA pairs after
three warmups, plus session-cold records and final saved-logit trajectories.
No RTL, clock, bitstream, DMA payload size, tile schedule or MMIO protocol changed.

| Model | Input→output tokens | Baseline request P50 s | Candidate request P50 s | Baseline→candidate tokens/s | Observed request speedup |
|---|---:|---:|---:|---:|---:|
| qwen3 |5→16|13.692|9.842|1.170→1.591|1.391x|
| qwen3 |32→8|14.208|10.238|0.557→0.782|1.388x|
| qwen3 |128→8|68.620|37.556|0.123→0.212|1.827x|
| deepseek-qwen |6→16|14.626|10.441|1.071→1.458|1.401x|
| deepseek-qwen |32→8|14.698|10.477|0.537→0.760|1.403x|
| deepseek-qwen |128→8|48.375|31.575|0.165→0.252|1.532x|

The strict matched comparator completed successfully. All60 measured CPU/FPGA
pairs per version matched tokens, and every corresponding baseline/candidate
record matched workload, token IDs, tile/byte counts, model files, runtime policy
and source differences limited to backend.py/qk_layout.py. All six candidate
saved native/teacher/free logit trajectories and exact source hashes were
independently rechecked; the eight standalone attention cases also pass.

The mechanism is reduced host preparation: vectorized Q/K packing and reuse of
prepared K/V within a GQA invocation. No cache survives a call. First-case stage
analysis and full comparison JSON retain preparation, transfer, submission,
polling and total timings. No hardware-cycle/bubble claim is supported here.

Observed median request improvements range1.388–1.827x and generated-throughput
ratios1.360–1.723x. Baseline/candidate CPU median ratios range0.805–1.111, indicating
material session variation. These sequential A/B results support retaining the
candidate, not attributing every percentage point solely to the change or
promising the same speedup on another server. FPGA full-model requests remain
slower than native CPU in all six cases. CPU uses eager FP32; the FPGA path has
an explicit FP16-QK/FP32-V FTZ policy. Results are not iso-precision peak hardware
throughput. TTFT excludes loading, tokenization, serving queues and text decoding.

Evidence: [full comparison CSV](evidence/prepared-gqa-complete01/comparison.csv),
[full metrics JSON](evidence/prepared-gqa-complete01/comparison.json), per-case raw
records linked from [detailed report](host-prepared-gqa.md), and frozen
[baseline](expanded-baseline.md). Timing percentiles are descriptive for10 measured
requests/backend, not reliable tail-SLA estimates.

Next: execute the prepared256/512/1024-token context correctness extension
serially, preserving all failures and explicit non-acceptance where applicable.
This six-case acceptance does not close broad language quality, Llama pretrained
weight access, or physical fault/reset/retrain recovery. No push or automatic
programming was performed.
