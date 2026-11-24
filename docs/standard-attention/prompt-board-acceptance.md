# Diverse-prompt board acceptance (eight pairs independently checked)

Frozen runtime cb5c4d3f, unchanged operator-loaded standard-attention image,151
xdma0/18:00.0. The16-run serial plan covers two pretrained models, four raw
completion prompts (narrative/arithmetic/Chinese/code), full and prefix schedules,
eight generated tokens per run. Each pair is independently checked locally against
saved native/teacher/free logits, runtime/MMIO source hashes, tokens and per-call
traffic. No software fallback, reset or programming is used.

| Model/prompt | Input→output tokens | Full→prefix tiles per FPGA trajectory | Max same-context logit absolute error | Independent review |
|---|---:|---:|---:|---|
| Qwen3 narrative |20→8|8064→7616|0.008964896202087402|Passed|
| Qwen3 arithmetic |27→8|8960→8512|0.008965373039245605|Passed|
| Qwen3 Chinese |20→8|8064→7616|0.009006619453430176|Passed|
| Qwen3 code |28→8|9408→8960|0.01139211654663086|Passed|
| DeepSeek-Qwen narrative |21→8|6048→5712|0.011656761169433594|Passed|
| DeepSeek-Qwen arithmetic |28→8|7056→6720|0.025495529174804688|Passed|
| DeepSeek-Qwen Chinese |21→8|6048→5712|0.012708425521850586|Passed|
| DeepSeek-Qwen code |29→8|7392→7056|0.01676034927368164|Passed|

For the accepted narrative pair, all saved corresponding full/prefix logits are
exactly equal and all eight generated tokens match CPU. Each FPGA trajectory
has224 attention calls; upload132120576→124780544 bytes, download33030144 bytes
unchanged. Teacher-forced and free generation each execute a separate trajectory.
[Compressed evidence and audit](evidence/prefix-prompt-board-qwen3-narrative/audit.json).

Remaining pairs are pending board completion and independent review. These are
raw completion/numerical consistency checks, not a benchmark of instruction
following, arithmetic correctness, general language quality or repeated speed.

The independently checked arithmetic pair also has exactly equal saved
full/prefix logits and all eight generated tokens match CPU. Source/MMIO hashes
and traffic match the frozen schedule:224 calls per trajectory,
146800640→139460608 upload bytes and33030144 download bytes unchanged.
[Arithmetic evidence](evidence/prefix-prompt-board-qwen3-arithmetic/audit.json).
This is numerical agreement on an arithmetic prompt, not proof of correct
mathematical reasoning.

The Chinese pair independently passes the same source/MMIO, saved-logit,
token and traffic checks. All eight tokens match CPU and corresponding full/prefix
logits are exactly equal;224 calls per trajectory,132120576→124780544 upload
bytes,33030144 download bytes unchanged.
[Chinese evidence](evidence/prefix-prompt-board-qwen3-chinese/audit.json).

All four Qwen prompt pairs now pass independent review. The code prompt
has exactly equal saved full/prefix logits and all eight generated tokens match
CPU. Its224 attention calls per trajectory upload154140672→146800640 bytes,
with33030144 download bytes unchanged. Source/MMIO hashes and per-call counts
match. [Code evidence](evidence/prefix-prompt-board-qwen3-code/audit.json).
This is numerical consistency, not execution or correctness of generated code.
DeepSeek prompt pairs remain pending independent acceptance.

DeepSeek narrative independently passes source/MMIO, saved-logit, token and
per-call traffic checks, matching the remote comparison. Corresponding full/prefix
logits are exactly equal and all eight tokens match CPU;224 calls per trajectory,
99090432→93585408 upload bytes,24772608 download bytes unchanged.
[Evidence](evidence/prefix-prompt-board-deepseek-qwen-narrative/audit.json).
Five of eight pairs are independently accepted; remaining DeepSeek prompts are pending.

DeepSeek arithmetic independently passes saved-logit, source/MMIO hash, token
and traffic checks, matching the remote comparator. All eight tokens match CPU;
corresponding full/prefix logits are exactly equal. Per trajectory:224 calls,
115605504→110100480 upload bytes,24772608 download bytes unchanged.
[Evidence](evidence/prefix-prompt-board-deepseek-qwen-arithmetic/audit.json).
Six of eight pairs now pass independent review; Chinese and code remain pending.

DeepSeek Chinese passes independent saved-logit, source/MMIO hash, token and
traffic review matching the remote comparator. All eight tokens match CPU and
full/prefix saved logits are exactly equal. Per trajectory:224 calls,
99090432→93585408 upload bytes,24772608 download bytes unchanged.
[Evidence](evidence/prefix-prompt-board-deepseek-qwen-chinese/audit.json).
Seven of eight pairs pass; only DeepSeek code remains pending.

## Final suite acceptance

All16 runs and eight comparisons completed; parent536874 and final child549997
are absent. Each pair independently passes local source/MMIO hash, saved logits,
token and traffic checks matching its remote comparator. All corresponding
full/prefix logits are exactly equal; eight generated tokens per case match CPU.
[Complete summary](evidence/prefix-prompt-board-complete01/summary.csv).
Earlier pending statements above record intermediate checkpoints and are superseded
by this final result. No repeated performance or broad quality claim is made.
Raw tensors remain on151 under runtime-cb5c4d3f/prompt-prefix-pairs01.
