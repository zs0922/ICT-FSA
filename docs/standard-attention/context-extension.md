# Longer-context board validation

Status: **running, not yet accepted**. The six-case candidate performance matrix
completed and was reviewed before this suite started. Qwen256 is the first case;
see the execution record below. No concurrent test, retry or reset.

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
