# Additional prompt coverage: software reference only

The pinned Qwen3-0.6B and DeepSeek-R1-Distill-Qwen-1.5B snapshots were tested on
four completion prompts: narrative, arithmetic, Chinese prose and Python code.
Each run uses native CPU, teacher-forced SA01 software protocol emulation and
independent free emulation, generating8 tokens. These are raw completion prompts,
not chat templates or a language-quality benchmark. No FPGA is accessed.

| Model | Prompt | Input tokens | Teacher/free tokens match native | Max same-context logit abs difference |
|---|---|---:|---|---:|
| Qwen3 | narrative |20|yes / yes|0.009167|
| Qwen3 | arithmetic |27|yes / yes|0.008866|
| Qwen3 | Chinese |20|yes / yes|0.009343|
| Qwen3 | code |28|yes / yes|0.010828|
| DeepSeek-Qwen | narrative |21|yes / yes|0.014571|
| DeepSeek-Qwen | arithmetic |28|yes / yes|0.026432|
| DeepSeek-Qwen | Chinese |21|yes / yes|0.013686|
| DeepSeek-Qwen | code |29|yes / yes|0.015795|

All eight processes exit0. Independent saved-artifact review verifies snapshot
locks, executed Python hashes against source45abc26e, finite logits, every saved
argmax, reported max/mean/RMS errors,224 attention calls per trajectory and exact
schedule/transfer counts. Every dispatch is labeled software-protocol-emulation.
The explicit FP16-QK/FP32-V FTZ policy differs from native FP32 and the emulation
uses software arithmetic, so this does not establish FPGA/PWL accuracy. The
arithmetic prompt's larger DeepSeek error is retained, not hidden by token match.
Timing is not a CPU/FPGA performance comparison. Full-grid scheduling is used;
this is not acceptance of the new prefix option.

Evidence: [audit](evidence/prompt-diversity-software01/audit.json), raw compressed
summaries/calls/provenance and exact commands in that directory. Full saved logits
remain under `/tmp/fsa-prompt-emulation01`, with hashes archived. This local run
did not interfere with the151 long-context board job. The next numerical stage
must run the same prompts on the actual board and inspect the saved results;
these software passes do not replace it or the missing Llama pretrained coverage.

## Reproduce without device access

Use the pinned Python/Torch/Transformers environment and verified snapshots from
pretrained-board-runner.md. Set `QWEN_SNAPSHOT`, `DEEPSEEK_SNAPSHOT` and a fresh
`RESULT_ROOT`; run from the source repository. This loads weights repeatedly,
executes CPU-only protocol emulation and stops on process failure. Review saved
numerical results even when exit codes are zero.

```bash
"$FSA_PYTHON" - <<'PY'
import json, os, subprocess, sys
from pathlib import Path
source = Path.cwd()
plan = json.loads((source/'examples/standard_attention/prompt_diversity.json').read_text())
out = Path(os.environ['RESULT_ROOT']); out.mkdir(parents=True, exist_ok=False)
for model, variable in [('qwen3', 'QWEN_SNAPSHOT'), ('deepseek-qwen', 'DEEPSEEK_SNAPSHOT')]:
    for prompt in plan['prompts']:
        case = out / (model+'-'+prompt['name'])
        command = [sys.executable, '-u', str(source/'examples/standard_attention/run_pretrained_emulation.py'),
                   '--model', model, '--snapshot', os.environ[variable], '--out', str(case),
                   '--prompt', prompt['text'], '--new-tokens', str(plan['new_tokens']), '--threads', '4']
        with (out/(case.name+'.log')).open('x') as log:
            result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
        (out/(case.name+'.exit-code.txt')).write_text(str(result.returncode)+'\n')
        result.check_returncode()
PY
```

## Same-source full-grid versus prefix software pairs

Source7d1ed122 adds an explicit `--causal-prefix` option to the software reference
runner (default off), with the mode recorded in provenance. Both modes were then
rerun on all eight model/prompt combinations:16 separate processes,8 generated
tokens each. This is the same source in both modes, not a comparison that silently
mixes the earlier runner revision with the new one.

All native/teacher/free token sequences match. Every saved full/prefix native,
teacher-forced and free logit tensor is exactly equal. Independent review also
matches pair provenance/input IDs and verifies finite saved logits, snapshot and
source hashes, numerical metrics,224 layer dispatches per trajectory and separate
schedule-derived traffic budgets. Completed tiles per trajectory change as below:

| Model | narrative | arithmetic | Chinese | code |
|---|---:|---:|---:|---:|
| Qwen3 |8064→7616|8960→8512|8064→7616|9408→8960|
| DeepSeek-Qwen |6048→5712|7056→6720|6048→5712|7392→7056|

Only prefill's masked future block is omitted for these short inputs. Cached
decode retains all visible KV blocks; no larger speedup is inferred. All runs are
software protocol emulation with zero FPGA calls, not the real RTL PWL arithmetic
or board timing. [Paired evidence](evidence/prompt-prefix-software01/audit.json)
retains raw compressed records and full-logit hashes. Full logits remain under
`/tmp/fsa-prefix-prompt-pairs01`.

To reproduce the paired experiment, run the command above twice in distinct fresh
result roots: once as written, once adding `--causal-prefix` to each child command.
Keep the same pinned source, environment, snapshots and prompt set. Inspect both
saved trajectories, not only the final token text. This does not replace the
pending same-source actual-board full/prefix gate on runtimecb5c4d3f; the new
software-reference CLI alone was not deployed into that runtime or the active151
context suite.

## Frozen actual-board extension plan

The [sixteen-run board plan](evidence/prompt-board-plan01/plan.json) uses the exact
four prompt texts and tokenizer IDs from the archived paired software results.
Each pinned Qwen/DeepSeek model runs full and prefix schedules with8 generated
tokens,224 attention calls per FPGA trajectory, and independently computed
schedule-specific tile/byte budgets. Archived software summaries were read back,
checked for matching native/teacher/free token sequences, and hashed; they are
not relabeled as board evidence.

Runtime remains cb5c4d3f and the currently operator-confirmed SA01 image. This
plan is **not executed**: first finish and review the active256/512/1024 context
suite, then confirm exclusive idle ownership and immutable sources. Run one
process at a time, stop on errors/divergence, retain saved logits and call records,
and use the same paired-model checker. No fallback, reset or automatic
programming is permitted. These raw completion prompts exercise different input
content; they do not establish instruction-following accuracy or general model
quality, and do not substitute for unavailable pretrained Llama weights.
