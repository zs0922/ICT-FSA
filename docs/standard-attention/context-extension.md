# Longer-context board validation

Status: **all six cases completed and independently checked**.
The six-case candidate performance matrix completed and was reviewed before this
suite started. Historical launch checkpoints below are retained. No concurrent
board test, retry or reset.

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

## Serial execution entry

`run_context_extension.py` requires the completed strict six-case A/B comparison
before any subprocess is started. It refuses existing case outputs and creates a
new orchestration directory. First inspect the saved plan's runtime/interpreter,
image hash, device/BDF and command paths. Only after current board ownership is
released and the A/B evidence reviewed:

```bash
"$FSA_PYTHON" "$TOOLS/examples/standard_attention/run_context_extension.py" \
  --plan "$PLAN_JSON" --comparison "$COMPARISON_JSON" \
  --out "$NEW_CONTEXT_CHECK_DIR-dry" --dry-run
"$FSA_PYTHON" "$TOOLS/examples/standard_attention/run_context_extension.py" \
  --plan "$PLAN_JSON" --comparison "$COMPARISON_JSON" \
  --out "$NEW_CONTEXT_CHECK_DIR"
```

Dry-run does not reserve hardware or establish that no other process uses it.
The live runner preserves separate child logs/exit codes, then checks actual
prompt IDs, native/teacher/free token equality, saved finite logits and argmax,
recomputed maximum logit error, both trajectories' attention/tile/byte totals and
XDMA execution labels. A failure stops before the next case. It does not retry,
reset, change the frozen runtime, or interpret a short correctness run as a
throughput benchmark. The result-review function was validated against saved
actual Qwen32→8 board outputs and rejects an altered expected tile count.
The subsequent execution record below supersedes this pre-launch checkpoint.

Corrupted-result regression (`test_context_review.py`) covers missing selected
tokens, NaN reported errors, NaN saved logits, incompatible vocabulary shapes,
logits inconsistent with selected IDs, incomplete individual calls hidden by
matching aggregate totals, wrong traffic totals, and software execution labels.
All eight corruptions are rejected; a valid synthetic fixture is accepted. These
are verifier tests, not hardware numerical results. The related offline source/
logit auditor also explicitly rejects nonfinite reported metrics.

The A/B prerequisite additionally requires the six distinct expected model/case
identities and exact input/output lengths. Tests reject duplicated cases,
missing cases, changed lengths, unfinished measurements, token divergence and
missing measured pairs. Six repeated copies of a passing case cannot unlock
long-context execution.

## Execution started after six-case review

The complete A/B comparator exited0; all six candidate saved trajectories and
source hashes were independently checked. Retention decision is recorded in
`prepared-gqa-acceptance.md` (commite8636205). No old model process remained.
Runtime source-file checksums and the context runner dry-run both passed before
launching the serial context suite on151.

Runtime: `/home/zhangsi/ICT-FSA/standard-attention-runtime-255c05b1`.
Tools: `context-tools-5d940448/`; orchestration outputs: `context-check01/`,
`context-check01.log`, terminal `context-check01.exit-code.txt`.
Per-case outputs: `context-extension01/`.
The first case is Qwen256→4. Launch is not acceptance; inspect child exit codes,
review progress records and saved results before claiming any context passed.
No programming/reset was performed; old outputs remain unchanged.

## Completed Qwen256→4 checkpoint

The first case completed; Qwen512 subsequently started in the same serial queue.
Independent review of saved tensors, source hashes against255c05b1, prompt IDs,
per-call and aggregate counts agrees with the runner. All four native,
teacher-forced and free argmax tokens match. Maximum same-context logit absolute
error is0.009057700634002686. Each FPGA trajectory completed112 layer calls and
137,536 tiles, uploading2,253,389,824 bytes and downloading69,730,304 bytes.

Single request observations: native4.355s, FPGA teacher-forced84.427s, FPGA
free86.635s. These are one-shot context validation observations, **not** a paired
performance benchmark or stable throughput estimate. The source/image is the
same as the accepted six-case A/B candidate; no hardware reset was used.
[Retained evidence](evidence/context-qwen3-in256-out4). This result does not
certify512/1024 contexts or broad language-model quality.

## Completed Qwen512→4 checkpoint

The512-token case completed normally; the serial queue then started Qwen1024.
Independent saved-tensor, prompt, source255c05b1 hash and per-call accounting
checks pass. All four native/teacher-forced/free selected tokens match. Maximum
same-context logit absolute error:0.009543418884277344. Per FPGA trajectory:
112 attention calls,503,104 completed tiles,8,242,855,936 uploaded bytes and
128,450,560 downloaded bytes. No fallback/reset/reprogramming occurred.

Single request observations: native6.728s, FPGA teacher-forced352.626s, FPGA
free354.534s. This is a one-shot context validation, not a stable performance
benchmark; do not combine it with the10-pair A/B throughput table. Evidence:
[context-qwen3-in512-out4](evidence/context-qwen3-in512-out4). The1024-token
result and the three DeepSeek context extensions remain unaccepted here.

## Completed Qwen1024→4 checkpoint

The1024-input/four-output case exited0 and passed both the runner and independent
saved-tensor/source/accounting review. All four native/teacher-forced/free tokens
match. Maximum same-context logit absolute error is0.009144306182861328. Each FPGA
trajectory completes112 layer calls and1,922,368 tiles, uploading31,496,077,312
bytes and downloading245,891,072 bytes. Exact source hashes match255c05b1.
[Retained evidence](evidence/context-qwen3-in1024-out4) includes raw compressed
summaries/calls/provenance and hashes of the saved logits. The serial script has
advanced to DeepSeek256; no reset or image change occurred.

| Single request observation | Seconds |
|---|---:|
| Native CPU, four output tokens |14.687|
| FPGA teacher-forced trajectory |1354.016|
| FPGA free trajectory |1322.614|
| FPGA free TTFT |1269.777|
| FPGA free first/second/third decode interval |18.103 /17.482 /17.252|

These are one-shot validation observations, not10-pair performance statistics.
Request timing begins with tokenized input and ends at final token selection;
loading/tokenization/text decoding are excluded. All model operations outside
attention still run on CPU. The result proves the tested1024-query model path,
not arbitrary long-context quality or long free-generation stability.

The free trajectory's summed per-head host stages are preparation26.844s,
upload197.804s, control submission590.995s, polling/wait370.907s and download4.475s.
Their sum does not exhaust total request time: other backend work and CPU model
operations are outside those stage timers. There is no hardware cycle measurement;
polling/wait must not be labeled pure FPGA execution time.

The measured1.92million tasks and29.33GiB upload per trajectory substantiate the
cost of full-grid prefill and repeated per-head uploads. The pending prefix mode
reduces theoretical tiles to1,019,200 for this workload, but no board speedup is
yet measured. It does not remove cached-decode's visible KV blocks. Batching
control descriptors and retaining KV on device would be separate larger changes;
they must not be credited to this host-only candidate or started by changing the
frozen context suite mid-run.

## Completed DeepSeek256→4 checkpoint

The256-input/four-output DeepSeek-R1-Distill-Qwen-1.5B case exited0. Independent
saved-logit, source255c05b1, prompt-ID and per-call/aggregate accounting review
passes. All four native/teacher-forced/free tokens match; maximum same-context
logit absolute error is0.011899590492248535. Per FPGA trajectory:112 attention
calls,103,152 completed tiles,1,690,042,368 upload bytes and52,297,728 download
bytes. Every recorded execution is real XDMA; no hidden CPU attention fallback.

One-shot request observations: native7.285s, teacher-forced78.453s, free79.194s.
These are context-validation observations, not repeated performance statistics.
[Retained evidence](evidence/context-deepseek-qwen-in256-out4) includes raw
compressed results and saved-logit hashes. The serial suite advanced to
DeepSeek512 without reset/reprogramming;512 and1024 are not yet accepted.

## Completed DeepSeek512→4 checkpoint

The512-input/four-output case exited0; independent saved-source/logit/prompt and
per-call accounting review passes. All four native/teacher-forced/free selected
tokens match. Maximum same-context logit absolute error:0.016707420349121094.
Each FPGA trajectory completed112 attention calls and377,328 tiles, uploaded
6,182,141,952 bytes and downloaded96,337,920 bytes. Source hashes match255c05b1;
all execution records are XDMA, with no reset or fallback.

Single request observations: native13.951s, teacher-forced275.376s and
free273.060s. These are one-shot correctness observations, not repeated latency
or throughput statistics. [Saved evidence](evidence/context-deepseek-qwen-in512-out4)
retains summaries/calls/provenance plus saved-logit hashes. The serial suite has
advanced to its last case, DeepSeek1024; that result is still unaccepted.

## Complete six-case review

The entire serial suite exited0 and its parent/model processes terminated.
DeepSeek1024→4 independently passes saved-logit, source255c05b1, token and
per-call/aggregate accounting checks: all four native/teacher/free tokens match,
maximum same-context logit absolute error0.007588624954223633. Each FPGA trajectory
completes112 attention calls and1,441,776 tiles, uploading23,622,057,984 bytes and
downloading184,418,304 bytes. No fallback, reset or image change was used.
[Final-case evidence](evidence/context-deepseek-qwen-in1024-out4).

| Model | Input→output | Native request s | FPGA free request s | FPGA free TTFT s | Max logit abs |
|---|---:|---:|---:|---:|---:|
|qwen3|256→4|4.355|86.635|71.614|0.009058|
|qwen3|512→4|6.728|354.534|324.803|0.009543|
|qwen3|1024→4|14.687|1322.614|1269.777|0.009144|
|deepseek-qwen|256→4|7.285|79.194|65.538|0.011900|
|deepseek-qwen|512→4|13.951|273.060|247.447|0.016707|
|deepseek-qwen|1024→4|26.614|857.796|815.836|0.007589|

All rows are **single request observations** from context correctness runs,
not repeated performance estimates. TTFT/request timing excludes model loading,
tokenization and text decoding. Different models and sequential sessions must
not be treated as an iso-workload hardware comparison. FPGA free throughput and
hardware-cycle/bubble improvements are not inferred from these observations.

[Suite summary CSV](evidence/context-suite-complete01/summary.csv) retains exact
values. The six independent case audits agree with the serial runner's progress
records; exit0 and completion marker are retained separately. The tested256/512/
1024 input paths are covered, but four generated tokens per case do not establish
long generation quality, arbitrary masks, physical recovery or Llama weight
coverage. Preserve the full-grid baseline before any candidate tests.

## Frozen next experiment: same-source causal-prefix context pairs

The [12-run plan](evidence/prefix-long-context-plan01/plan.json) reuses the exact
256/512/1024 prompts and token IDs from the accepted six cases, but executes both
full and prefix schedules on cb5c4d3f. Previous full-grid records are independently
reviewed again and hashed in [prior reviews](evidence/prefix-long-context-plan01/prior-reviews.json).
This is a plan, not new board evidence. Start only after the current repeated
benchmark finishes and is reviewed; the board remains serial and exclusive.

For Qwen1024→4, expected tiles per trajectory are1,922,368→1,019,200;
DeepSeek1024→4 is1,441,776→764,400. Uploads follow16KiB/tile, download bytes remain
unchanged. These are schedule budgets, not measured time reductions. Each run
includes native, teacher-forced and free generation, and paired acceptance must
recompute numerical and per-call traffic evidence and compare saved logits.
The experiment stops on errors/divergence and never resets, retries or programs
the board automatically. It does not replace repeated performance or physical
fault/recovery acceptance.


The frozen paired context driver has now started after complete benchmark acceptance (`cb17f6b4`). First case: Qwen256 full-grid; parent391359 and child391370 were observed live. See [launch record](evidence/prefix-context-driver01/launch.json). This is running status, not numerical acceptance. No new image, reset or concurrent board workload was introduced.

## First prefix context pair independently accepted: Qwen256→4

Both cb5c4d3f schedules completed. Local review reproduces the remote paired
result, verifies source/MMIO hashes and saved-logit errors, and confirms all
native/teacher/free full/prefix logits are exactly equal. All four generated
tokens match CPU. Maximum same-context logit absolute error is0.009057700634002686
in both modes.

Per FPGA trajectory,112 attention calls complete137536 full-grid tiles versus
83776 prefix tiles. Upload changes2253389824→1372585984 bytes; download remains
69730304 bytes. This is numerical/traffic acceptance, not repeated performance
or broad quality acceptance. [Archived evidence](evidence/prefix-context-qwen3-in256-out4/audit.json).
The serial suite has advanced to Qwen512; other context pairs remain pending.

## Qwen512→4 prefix context pair independently accepted

Both schedules pass independent saved-logit, source/MMIO hash, token and traffic
checks. Every saved full/prefix native/teacher/free logit tensor is exactly equal;
all four generated tokens match CPU. Maximum same-context logit absolute error
is0.009543418884277344 in both modes.

Each FPGA trajectory completes112 attention calls. Full-grid503104 tiles become
280896 prefix tiles; upload8242855936→4602200064 bytes, with128450560 download
bytes unchanged. This establishes numerical/traffic agreement for this context,
not repeated performance or broad language quality. [Raw compressed evidence and audit](evidence/prefix-context-qwen3-in512-out4/audit.json).
The serial suite has advanced to Qwen1024 full-grid; Qwen1024 and all three
DeepSeek context pairs remain pending.

## Qwen1024→4 prefix context pair independently accepted

All three Qwen context pairs are now independently checked. At1024 inputs,
full/prefix saved native/teacher/free logits are exactly equal, all four generated
tokens match CPU, and maximum same-context logit absolute error is
0.009144306182861328 in both schedules. Source/MMIO hashes and per-call/aggregate
counts pass independent local review matching the remote comparator.

Per FPGA trajectory:112 attention calls,1922368→1019200 tiles,
31496077312→16698572800 upload bytes, and245891072 download bytes unchanged.
This confirms the expected omission of masked future blocks through1024 input
tokens; it does not establish repeated long-context performance or general
model quality. [Evidence](evidence/prefix-context-qwen3-in1024-out4/audit.json).
The serial driver has moved to DeepSeek256; its256/512/1024 pairs remain pending.

## Next diverse-prompt board driver prepared (not executed)

The frozen [serial driver](evidence/prompt-board-driver01/driver.py) consumes the
[16-run plan](evidence/prompt-board-plan01/plan.json): Qwen3 and DeepSeek-Qwen,
narrative/arithmetic/Chinese/code prompts, full and prefix schedules, eight output
tokens each. It requires all six context pairs to finish and an independent review
whose hashes match their actual comparison files. It checks frozen runtime and
comparator hashes and idle XDMA nodes before starting, stops on the first failed
run/comparison, and never resets or programs the FPGA. Source syntax was checked;
this driver has not yet run on the board. The live DeepSeek context suite retains
exclusive device use until its completion and review.

## DeepSeek256→4 prefix context pair independently accepted

Local saved-logit, source/MMIO hash, token, and per-call traffic checks match the
remote comparison. Full/prefix native, teacher-forced, and free-running saved
logits are exactly equal; all four generated tokens match CPU. Maximum
same-context logit absolute error is 0.011899590492248535 in both schedules.

Per FPGA trajectory, 112 attention calls complete 103152→62832 tiles;
upload is 1690042368→1029439488 bytes and download remains 52297728 bytes.
[Evidence](evidence/prefix-context-deepseek-qwen-in256-out4/audit.json) establishes
numerical and traffic agreement for this case, not repeated long-context speed
or general model quality. The serial suite has advanced to DeepSeek512 full-grid;
its 512 and 1024 pairs still require completion and independent review.

## DeepSeek512→4 prefix context pair independently accepted

The fifth pair passes independent saved-logit, source/MMIO hash, token and traffic
review, matching the remote comparator. Full/prefix native, teacher-forced and
free-running saved logits are exactly equal; all four generated tokens match CPU.
Maximum same-context logit absolute error is 0.016707420349121094 in both modes.

Per FPGA trajectory: 112 attention calls, 377328→210672 tiles,
6182141952→3451650048 upload bytes, and 96337920 download bytes unchanged.
[Archived evidence](evidence/prefix-context-deepseek-qwen-in512-out4/audit.json)
proves numerical/traffic agreement for this case, not repeated performance or
broad language quality. DeepSeek1024 full-grid has started; the sixth pair remains
pending completion and independent review.


## Six paired long-context trajectories independently accepted

DeepSeek1024 completes the matrix. Both modes match CPU's four generated tokens;
all saved full/prefix native, teacher-forced and free-running logits are exactly
equal. Its maximum same-context logit absolute error is0.007588624954223633.
Per FPGA trajectory:112 calls,1441776→764400 tiles,
23622057984→12523929600 upload bytes,184418304 download bytes unchanged.

The [six-pair summary](evidence/prefix-context-complete01/summary.csv) records
all independent local checks matching remote comparisons. The serial parent and
last child have exited and the final marker records12 runs/6 pairs. Source/MMIO
hashes and saved tensors were independently checked for every pair. Raw results
remain under runtime-cb5c4d3f/context-prefix-pairs01 on151; compressed evidence
and raw tensor hashes are retained per case. This establishes numerical and
traffic agreement for these prompts, not broad quality or repeated long-context
performance. No reset/programming was performed.

## Diverse-prompt board suite started after six-pair review

Following the complete independent context review, the frozen driver and plan
were copied as new runtime files and launched on151. Parent536874 and child536882
were confirmed live with `START qwen3-narrative-full`, establishing that context
review, source/checker hashes and idle-device prerequisites passed. The suite
runs16 serial cases (two models × four prompts × two schedules), eight outputs
each, with pairwise saved-logit comparisons. [Launch record](evidence/prompt-board-launch01/launch.json).
This supersedes the earlier not-executed driver status only; prompt correctness
is pending actual completion and independent review. No programming or reset.
