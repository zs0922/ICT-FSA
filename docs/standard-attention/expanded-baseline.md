# Expanded pre-optimization baseline

## Purpose and frozen scope

The user requested a broader baseline before optimization. The existing source,
standard-attention bitstream and model snapshots remain unchanged. Six serial
cases run on151 `xdma0 / 0000:18:00.0` with exclusive access already confirmed.
This adds orchestration and reporting only; no backend, RTL, programming or reset
change. Earlier outputs remain intact. Runtime/source checkpoint: `e1516238`;
bit SHA256 `91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43`.

| Models (each) | Input workload | Generated tokens |
|---|---|---:|
| Qwen3-0.6B / DeepSeek-R1-Distill-Qwen-1.5B | `The capital of France is` (5 / 6 actual tokens) |16|
| Both | Exactly32 tokenizer input tokens |8|
| Both | Exactly128 tokenizer input tokens |8|

The32/128-token inputs are synthetic repeated English text, chosen for throughput
scaling rather than model-quality evaluation. Actual tokenized lengths are
recorded, including model-specific special tokens. Generation uses a fixed number
of greedy selections, including after EOS if encountered: this is not a serving
completion-length or task-quality benchmark. Existing4-token measurements remain
separate evidence.

Each case has1 session-cold request,3 warmups per backend and10 measured CPU/FPGA
pairs, alternating order. Model and FPGA transport are reused within the case;
each request starts a fresh model KV cache. Four Torch CPU threads are used.
Native CPU uses FP32 eager attention; FPGA uses the explicitly documented FP16-QK,
FP32-V/FTZ policy. This is an application-path comparison, not identical arithmetic.
CPU and FPGA jobs run serially; background host load is sampled every10 seconds.
CPU affinity, power governor and NUMA are not locked, and no maximum-concurrency
throughput claim is made.

## Metrics

- TTFT: tokenized input entering model to first greedy token selection.
- Request latency: same start to final greedy token selection.
- ITL: intervals between successive generated token selections.
- TPOT: mean ITL per request, excluding the first token.
- Generated tokens/s: sum of generated tokens divided by sum of measured request
  times, including prefill. No model loading/tokenization/text decoding or queue.
- Decode tokens/s: number of post-first-token selections divided by summed ITL.
- Requests/s: completed measured requests divided by summed request times.
- Mean/min/max/P50/P90/P95/P99 for latency; percentiles use linear interpolation.
  With10 measured requests per backend, high percentiles are descriptive only,
  not reliable tail-SLA estimates. Pooled ITLs are correlated within each request.
- Per-head prepare, upload, submit, wait, download and total times, plus tile
  counts, layer dispatches and transfer bytes. Stage medians need not add to the
  total median. Polling includes host latency and is not a hardware-cycle timer.
- Per-pair token agreement; same-context final-run logit errors and free-generation
  agreement. Divergence is recorded, not silently treated as quality acceptance.
- Cold request separate from warmed measurements; host load/memory/process RSS
  samples are retained, not labeled device power or FPGA memory utilization.

Unavailable: actual hardware-cycle/bubble counters, board energy, continuous
PCIe bandwidth utilization, queueing/service latency and concurrent serving
throughput. These are not inferred from wall time.

## Run and inspect

New helpers are `examples/standard_attention/run_baseline_matrix.py` and
`summarize_baseline_matrix.py`. The matrix wrapper invokes the unchanged staged
`run_pretrained_fpga.py`. A protocol/device failure stops the matrix with no retry,
reset or continuation to the next case. It does not automatically optimize code.

On151 the active result root is:

```text
/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238/baseline-matrix01
```

Its parent contains `baseline-matrix01.launch.log`, `.pid`, `.launch.sh` and,
when finished, `baseline-matrix01.exit-code.txt`. The root stores exact commands
and prompts in `matrix.json`, per-case logs and result directories,
`progress.jsonl`, and `host-samples.jsonl`. `completed.json` appears only after all
six child commands exit0; it is not a numerical quality stamp.

A separate read-only watcher runs the summarizer after the matrix exits:
`baseline-matrix01-report/summary.json` and `summary.csv`. Check the matrix exit
code, all six case statuses and token/logit evidence before accepting measurements.
Incomplete/failed samples are not reported as successful benchmark results.
The full raw traces stay on151; preserve them for later optimized comparisons.

To reproduce in a new directory using the same runtime environment:

```bash
export RUNTIME=/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238
export PYTHONPATH="$RUNTIME/model-packages-attempt02"
export PYTHON=/home/zhangsi/ICT-FSA/ict-fsa-a150-llm-attempt01/source/generators/fsa/python/.venv/bin/python
# Run only when the board is free; do not overlap the active matrix.
"$PYTHON" "$RUNTIME/run_baseline_matrix_v1.py" \
  --runtime "$RUNTIME" --out "$RUNTIME/baseline-matrix-NEW" \
  --device xdma0 --bdf 0000:18:00.0 \
  --bit-sha256 91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43
python3 "$RUNTIME/summarize_baseline_matrix_v1.py" \
  --matrix "$RUNTIME/baseline-matrix-NEW/matrix.json" \
  --out "$RUNTIME/baseline-matrix-NEW-report"
```

The dry run validated both tokenizers and all six commands without device access.
Four reporting tests cover percentiles, distinct throughput denominators, missing
hardware completions and failed samples. The summarizer was also cross-checked
against both completed earlier10-pair board runs. Matrix acceptance is pending
actual completion; deployment of a helper is not a test result.

## First completed expansion: Qwen short prompt,16 generated tokens

Archived independently of the still-running matrix in
[evidence/expanded-baseline-qwen16](evidence/expanded-baseline-qwen16).
All28 cold/warm/measured requests completed; all generated token sequences match.
Each FPGA request has448 layer attention calls and8960 completed tiles. The final
teacher-forced run has maximum absolute logit error0.0166111.

| Metric | CPU | FPGA attention path |
|---|---:|---:|
| Whole-request generated tokens/s |6.717643|1.170084|
| Decode-only tokens/s |7.006252|1.167821|
| TTFT P50 / P95, seconds |0.250380 /0.273060|0.794474 /0.952667|
| Request P50 / P95, seconds |2.313516 /2.768195|13.691830 /14.568220|
| Pooled ITL P50 / P95, seconds |0.137332 /0.167383|0.742557 /1.224311|

Input is5 tokens. These are10 measured requests per backend; cold/warm samples
are excluded from the table and preserved in raw evidence. Other matrix cases
remain pending at this checkpoint and must not inherit this case's acceptance.

## Second completed expansion: Qwen32 input tokens,8 generated

Evidence: [expanded-baseline-qwen32](evidence/expanded-baseline-qwen32). Both source
hashes and saved teacher-forced logits were independently checked.

| Metric | CPU | FPGA attention path |
|---|---:|---:|
| Whole-request generated tokens/s |4.996256|0.557325|
| Decode-only tokens/s |7.753182|0.607555|
| TTFT P50 / P95, seconds |0.684773 /0.762821|2.804109 /2.923280|
| Request P50 / P95, seconds |1.573930 /1.704473|14.207747 /14.793400|
| Pooled ITL P50 / P95, seconds |0.126529 /0.134391|1.618225 /1.860196|

The128-token Qwen and three expanded DeepSeek cases were still running/pending
at this checkpoint. No optimization was deployed to their runtime.

Numerical observations: final native/free token agreement = True; maximum same-context logit absolute error = 0.009700775146484375; measured matching token pairs = {'matching_pairs': 10, 'complete_pairs': 10}.

## Third completed expansion: Qwen128 input tokens,8 generated

Source hashes and saved logits independently rechecked. Evidence: [expanded-baseline-qwen128](evidence/expanded-baseline-qwen128).

| Metric | CPU | FPGA attention path |
|---|---:|---:|
| Generated tokens/s |2.449388|0.122925|
| Decode tokens/s |5.185426|0.208886|
| TTFT P50 seconds |1.766032|32.708293|
| TTFT P95 seconds |2.620235|34.223463|
| Request P50 seconds |3.039306|68.620368|
| ITL P50 seconds |0.167757|4.819059|

Measured token agreement: {'matching_pairs': 10, 'complete_pairs': 10}. Final native/free token agreement: True. Maximum same-context logit absolute error: 0.012643814086914062.

## Fourth completed expansion: DeepSeek6 input tokens,16 generated

Source hashes and saved logits independently rechecked. Evidence: [expanded-baseline-deepseek16](evidence/expanded-baseline-deepseek16).

| Metric | CPU | FPGA attention path |
|---|---:|---:|
| Generated tokens/s |2.706339|1.071384|
| Decode tokens/s |2.856982|1.085452|
| TTFT P50 seconds |0.642708|1.106948|
| TTFT P95 seconds |0.739074|1.199640|
| Request P50 seconds |5.659854|14.626352|
| ITL P50 seconds |0.334070|0.844525|

Measured token agreement: {'matching_pairs': 10, 'complete_pairs': 10}. Final native/free token agreement: True. Maximum same-context logit absolute error: 0.020809650421142578.

## Fifth completed expansion: DeepSeek32 input tokens,8 generated

Source hashes and saved logits independently rechecked. Evidence: [expanded-baseline-deepseek32](evidence/expanded-baseline-deepseek32).

| Metric | CPU | FPGA attention path |
|---|---:|---:|
| Generated tokens/s |1.746939|0.536896|
| Decode tokens/s |3.019776|0.641350|
| TTFT P50 seconds |2.294832|4.047707|
| TTFT P95 seconds |2.373420|4.288429|
| Request P50 seconds |4.369961|14.697933|
| ITL P50 seconds |0.290810|1.521742|

Measured token agreement: {'matching_pairs': 10, 'complete_pairs': 10}. Final native/free token agreement: True. Maximum same-context logit absolute error: 0.015334129333496094.

## Complete frozen six-case baseline

All six cases completed before the candidate was started. Source e1516238; unchanged A150/APB100 standard-attention bitstream. Each row contains 10 measured requests/backend after three warmups; session-cold measurements are retained separately. Full statistics: [CSV](evidence/expanded-baseline-complete01/summary.csv), [JSON](evidence/expanded-baseline-complete01/summary.json).

| Model | Input / output tokens | CPU tokens/s | FPGA tokens/s | CPU / FPGA TTFT P50 (s) | CPU / FPGA request P50 (s) |
|---|---:|---:|---:|---:|---:|
| qwen3 | 5 / 16 | 6.7176 | 1.1701 | 0.2504 / 0.7945 | 2.3135 / 13.6918 |
| qwen3 | 32 / 8 | 4.9963 | 0.5573 | 0.6848 / 2.8041 | 1.5739 / 14.2077 |
| qwen3 | 128 / 8 | 2.4494 | 0.1229 | 1.7660 / 32.7083 | 3.0393 / 68.6204 |
| deepseek-qwen | 6 / 16 | 2.7063 | 1.0714 | 0.6427 / 1.1069 | 5.6599 / 14.6264 |
| deepseek-qwen | 32 / 8 | 1.7469 | 0.5369 | 2.2948 / 4.0477 | 4.3700 / 14.6979 |
| deepseek-qwen | 128 / 8 | 1.2467 | 0.1654 | 3.9247 / 24.8168 | 6.4241 / 48.3749 |

All 60 measured CPU/FPGA pairs generated matching tokens. This is a fixed-token workload check, not a broad language-quality acceptance. Timing excludes model loading, tokenization and service queuing. FPGA replaces attention only; other model operations remain on CPU. Hardware cycle/bubble metrics are unavailable in this runtime.

The final DeepSeek128 case has independently rechecked saved logits (maximum absolute difference 0.01265573501586914), source hashes and dispatch accounting: [evidence](evidence/expanded-baseline-deepseek128). The FPGA path is currently slower than CPU in every measured case. Do not combine these standard causal pretrained-model measurements with the historical noncausal attention microbenchmark.
