# Llama finite numerical extension

Model/runtime source: `e8ff17ed`; frozen serial tools `7104ff5e`; unchanged
operator-confirmed standard-attention image. Original source/build/results
remain retained. These are fixed-token numerical trajectories, not repeated
performance or EOS-aware model-quality benchmarks.

| Case | State | Full→prefix tiles per trajectory | Maximum FPGA/CPU logit error |
|---|---|---:|---:|
| 32-input/16-output decode | Independently accepted | 25,088→24,576 | 0.00874329 |
| Fixed-date45-input/16-output chat | Independently accepted | 33,792→32,256 | 0.01970196 |
| 256-input/4-output | Independently accepted | 157,184→95,744 | 0.00913334 |
| 512-input/4-output | Independently accepted | 574,976→321,024 | 0.00885010 |
| 1024-input/4-output | Full-grid running | Pending | Pending |

## 32-input/16-output decode

CPU, protocol emulation and actual FPGA teacher-forced/free trajectories select
identical16 output tokens. Corresponding full/prefix native/teacher/free logits
are bitwise equal. All saved logits are finite and agree with recorded argmax
and same-context maximum error; source hashes checked against `e8ff17ed`.

Each FPGA trajectory has256 layer attention calls. Full25,088 tiles,
205,520,896 upload bytes; prefix24,576 tiles,201,326,592 upload bytes.
Download35,651,584 bytes unchanged. Every submitted tile completes through
actual XDMA transport; no software fallback.

[Independent paired evidence](evidence/llama-extension-decode32-pair01/comparison.json)
contains compressed calls, provenance and summaries plus raw-logit hashes.
Raw tensors remain on151 under
`standard-attention-runtime-e8ff17ed/extension-results-attempt01/`.

The next software case was observed live under parent1318677. Parent/log and
per-case files establish progress; frozen7104ff5e aggregate JSON updates only
after pairs and can retain stale progress labels while running. Its future
progress-record correction is separately committed73774764 and has not been
applied over the running tools. No board reset/programming occurred.

## 45-input/16-output fixed-date chat

Software and actual FPGA trajectories independently pass, with256 layer calls
per FPGA trajectory, all16 CPU/emulated/FPGA tokens matching, finite saved
logits and source hashes checked. Full/prefix native/teacher/free corresponding
logits are bitwise equal; maximum FPGA/CPU logit difference0.01970196.
Full33,792→prefix32,256 tiles; upload276,824,064→264,241,152 bytes;
download37,748,736 bytes unchanged.
[Paired evidence](evidence/llama-extension-chat45-pair01/comparison.json).

The first seven generated tokens decode as `The capital of France is Paris.`;
token8 is128009 (`<|eot_id|>`), included in the pinned generation-config EOS
list. The fixed16-token numerical benchmark deliberately continues afterward:
`<|start_header_id|>assistant<|end_header_id|>\n\nThat's correct.`
This continuation is not a new user conversation or a complete-answer quality
measurement. Preserve these original fixed-count results and timing boundaries.
Standard framework generation stopping at EOS remains a separate client-level
acceptance item; the attention arithmetic and mask tests do not prove it.

The serialized board matrix has now entered256-input full-grid verification.

## 256-input/4-output context

Independent saved-logit, source-hash and exact-traffic review passes. All four
CPU/FPGA tokens match; corresponding full/prefix native/teacher/free logits
are bitwise equal. Maximum same-context logit error0.00913334. Each trajectory
contains64 actual layer calls. Full157,184→prefix95,744 tiles;
upload1,287,651,328→784,334,848 bytes; download39,845,888 bytes unchanged.
[Paired evidence](evidence/llama-extension-context256-pair01/comparison.json).
This is a one-shot numerical/traffic result, not a repeated performance claim.
The existing frozen matrix has entered512-token full-grid verification.

## 512-input/4-output context

Independent source/saved-logit/argmax/traffic review passes. All four CPU/FPGA
tokens match and corresponding full/prefix native/teacher/free logits are
bitwise equal. Maximum same-context logit error0.00885010;64 actual layer
calls per trajectory. Full574,976→prefix321,024 tiles;
upload4,710,203,392→2,629,828,608 bytes; download73,400,320 bytes unchanged.
[Paired evidence](evidence/llama-extension-context512-pair01/comparison.json).
These one-shot trajectories do not establish repeated512-token performance.

## 1024-input/4-output context

All five finite extension pairs now pass independent review. For1024 input,
source hashes match frozene8ff17ed, all four CPU/FPGA tokens match and saved
corresponding native/teacher/free full/prefix logits are bitwise equal.
Maximum FPGA/CPU logit error0.00631022. Each trajectory completes64 layer calls.
Full2,196,992→prefix1,164,800 tiles; upload17,997,758,464→9,542,041,600
bytes; download140,509,184 bytes unchanged.
[Paired evidence](evidence/llama-extension-context1024-pair01/comparison.json).
The earlier [full-only record](evidence/llama-extension-context1024-full01/review.json)
is retained. These are one-shot numerical/traffic checks, not repeated
long-context performance acceptance or broad language-quality measurement.

The matrix parent1318677 has exited; the separately frozen EOS-aware client
worker has checked all five pairs and begun actual FPGA full-mode generation.
Its acceptance remains separate from this completed fixed-token matrix;
see [standard generation review](standard-generate-review.md).
