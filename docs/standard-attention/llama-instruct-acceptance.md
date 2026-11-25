# Llama-3.2-1B-Instruct acceptance

User-provided alternative to the originally planned Llama base model. It is not
the same checkpoint; earlier Qwen/DeepSeek acceptance does not cover this model.

- Repository: `meta-llama/Llama-3.2-1B-Instruct`.
- Snapshot: `9213176726f574b556790deb65791e0c5aa438b6`.
- Source on 151: `/home/zhangsi/ICT-FSA/model-snapshots/Llama-3.2-1B/models--meta-llama--Llama-3.2-1B-Instruct/snapshots/9213176726f574b556790deb65791e0c5aa438b6`.
- 16 layers, 32 query heads, 8 KV heads, head dimension 64, hidden size 2048.
- All immediate snapshot files SHA256 pinned in
  `examples/standard_attention/llama_instruct_snapshot.json`; weights stay on 151.
- Float32 CPU reference and explicit FP16 Q/K, FP32 V, subnormal flush backend
  policy; model retains RoPE, projections, MLP, normalization and KV cache.
- First gate uses raw completion, not a chat template. It is a dispatch and
  numerical test, not an instruction-following quality evaluation.

Current status: actual pretrained software and FPGA raw-completion cases pass,
including 6/32/128 input tokens and four outputs. Full/prefix corresponding
logits are exactly equal. Fixed-date chat acceptance also passes; both32/128 repeated performance pairs pass. Physical recovery remains unverified. Old results are retained.

## First actual pretrained acceptance (2026-11-25)

Frozen source `cd1b5753`, runtime on 151:
`/home/zhangsi/ICT-FSA/standard-attention-runtime-cd1b5753`.
Software result `software-raw-out4-attempt01`; board result
`board-raw-out4-attempt01`. Both use raw prompt `The capital of France is`,
6 input tokens including BOS, 4 generated tokens, 4 CPU threads.

CPU, emulation and actual FPGA teacher-forced/free trajectories select
`[12366, 13, 578, 469]` (` Paris. The E`). Software maximum logit error
0.00426960; FPGA maximum logit error 0.00521660. Saved finite logits, argmax,
source hashes, actual XDMA execution and exact traffic independently checked.
Each FPGA trajectory: 64 layer calls, 2048 submitted/completed tiles,
16,777,216 upload bytes and 8,388,608 download bytes.

Single-run CPU request 1.36804s (TTFT 0.54954s, 2.92389 tokens/s); FPGA free
request 3.71161s (TTFT 1.60306s, 1.07770 tokens/s). These exclude model
loading/tokenization and are not repeated performance acceptance. No hardware
cycle counter or bubble measurement is available from this run.

[Archived evidence](evidence/llama-instruct-first01/audit.json) includes compressed
summaries/provenance/calls and logits hashes. Raw tensors remain on 151.
The existing generic saved-result audit requires repeated benchmark evidence
and rejected this single run as measurement incomplete; the independent
first-case audit covers numerical/participation evidence only.

Next: longer contexts, fixed-date chat-template cases and repeated CPU/FPGA measurements.
Instruction-following quality and physical fault recovery remain unverified.

## Paired scheduler and context extension

Checker change `d7c7aa3f` computes explicit 16-layer, d64 budgets; three
focused tests pass, including earlier Qwen fixture/corruption checks. The first
6-input/4-output FPGA full/prefix pair passes independent saved-tensor and exact
traffic review: all corresponding logits are bitwise equal. Both have 2048
tiles because this input fits one query tile; no traffic improvement claimed.
[Paired evidence](evidence/llama-instruct-prefix-first01/comparison.json).

Four serialized 32/128-input, 4-output board runs have been launched under
`standard-attention-runtime-cd1b5753/context32-128-driver.py`. The driver stops
on command failure or token disagreement. All four runs completed, and both pairs passed independent saved-logit, source
hash and exact-traffic review. Frozen driver is archived with paired evidence.

| Input→output tokens | Full→prefix tiles | Full→prefix upload bytes | Maximum logit error vs CPU |
|---|---:|---:|---:|
| 32→4 | 6656→6144 | 54,525,952→50,331,648 | 0.00657845 |
| 128→4 | 46,592→32,256 | 381,681,664→264,241,152 | 0.00912571 |

Evidence: [32-token pair](evidence/llama-instruct-context32-pair01/comparison.json),
[128-token pair](evidence/llama-instruct-context128-pair01/comparison.json).
Counts/bytes are per teacher-forced or free trajectory. All four outputs match
native CPU; this is numerical/traffic evidence, not repeated performance.

## Chat reproducibility

`--chat-template` calls the pinned tokenizer template directly with one user
message and the assistant generation prefix; tokenization does not add a second
BOS. Template `date_string` is explicitly fixed to `26 Jul 2024` (the template's
historical fallback), rather than evaluating today's date. This is a reproducible
synthetic system date, not a statement about current time. Provenance records
template mode and date, and paired checks require matching values.

The exploratory `standard-attention-runtime-7d2e7a38/software-chat-out4-attempt01`
used the template's default date. Four CPU/emulated tokens matched, but it is
preserved as exploratory evidence and is superseded by fixed-date validation.

## Fixed-date chat gate passed

Frozen host `e8ff17ed` completed software and actual FPGA chat full/prefix cases
under `standard-attention-runtime-e8ff17ed`. User prompt:
`What is the capital of France? Answer briefly.` Template input45 tokens
(includes pinned system date/role markers and one BOS); four outputs
`[791, 6864, 315, 9822]` (`The capital of France`) match CPU, emulation and both
FPGA trajectories. This intentionally truncated output is a numerical dispatch
case, not a complete-answer or instruction-following quality pass.

All saved corresponding full/prefix logits are bitwise equal; maximum FPGA/CPU
logit error0.00988889 (software0.01008606). Each trajectory has64 attention
dispatches; full9216→prefix7680 tiles, upload75,497,472→62,914,560 bytes;
download12,582,912 bytes unchanged. Source/model/mode/date, single BOS, finite
saved logits and exact traffic were independently checked.
[Chat paired evidence](evidence/llama-instruct-chat-pair01/comparison.json).

The frozen serial driver then entered32/128-token full/prefix repeated
benchmarks: one cold pair,3 warmups,10 measured CPU/FPGA pairs per mode. Driver
PID1294006 was observed live with its actual benchmark child. Results remain
pending independent review. [Reproduction commands](llama-instruct-reproduction.md)
cover software, actual board and paired performance invocation.

## First repeated performance case (full-grid32→4)

`standard-attention-runtime-e8ff17ed/benchmark-in32-out4-full-attempt01` completed
all28 protocol samples (cold pair,3 warmup pairs,10 measured pairs), then saved
reference/teacher/free logits. Independent `check_samples` with explicit Llama
dimensions and `audit_saved_model_result` both pass. All10 measured CPU/FPGA
outputs match; exact dispatches/tiles/bytes, finite timings and timing-boundary
sums pass. Raw samples and audit are retained in
`evidence/llama-benchmark32-full01`.

| Backend | Request P50 seconds | TTFT P50 seconds | Generated tokens/s |
|---|---:|---:|---:|
| CPU eager FP32 | 2.866438 | 2.026169 | 1.394160 |
| FPGA attention + host model | 7.367393 | 3.453697 | 0.527571 |

Rates divide all40 measured generated tokens by total measured request time.
The full model path remains slower than CPU. Prefix comparison and128-token
performance are still running; this case alone cannot establish optimization
speedup. Host observation during the next prefix launch:32 logical CPUs,
load averages3.179/2.506/1.468; this is one observation, not proof of idle-host
isolation throughout the measurement. No CPU affinity was imposed.

## Repeated32-token pair accepted

Full/prefix32→4 repeated samples and saved trajectories now independently pass.
Request P50 full7.367393s→prefix7.246200s; CPU2.866438s→2.934364s. The modest
change is subject to session drift; it does not establish robust speedup.
[Full performance report](llama-instruct-performance.md). The128-token pair
remains running. Remaining numerical coverage is explicitly budgeted in
[the finite extension plan](llama-remaining-numerical-plan.json); it has not
been launched and does not count as acceptance.

## Finite extension planner

`plan_llama_extension.py` now emits the ten planned commands without device
access. Its explicit model dimensions and tokenized workloads were checked
locally using the actual SHA-pinned tokenizer files (not weights): all requested
32/45/256/512/1024 input counts, one BOS, output counts and full/prefix/chat
flags match. [Planner review](evidence/llama-extension-planner01/review.json).
This is a planning/tokenization check only. The current128-token repeated
benchmark must finish and be independently accepted before those jobs launch.

## Serial extension executor prepared

`run_llama_extension.py` recomputes32/128 repeated prerequisite reviews from
raw evidence, verifies frozen runtime/MMIO hashes, refuses existing outputs,
checks expected workload/budget/mode before launch, and stops on first failure.
New16-output cases pass software emulation first. Both modes are reviewed using
exact prompt/traffic/logit checks before proceeding. Two mocked tests pass
(five admission rejection subcases plus dry-run/first-software-failure checks).
[Evidence](evidence/llama-extension-executor01/review.json). Actual extension
execution has not started; this does not certify physical fault recovery.

## 128-input repeated full-grid result

The full-grid128→4 mode is now independently accepted:10 measured token pairs
match CPU, all28 protocol rows and final logits/source/traffic checks pass.
CPU request P504.371389s versus FPGA38.042542s; FPGA throughput0.107939tokens/s.
[Evidence](evidence/llama-benchmark128-full01/audit.json). Prefix mode is running;
no paired performance decision is made yet.

## Repeated matrix complete

Both32/128-input repeated full/prefix pairs now pass independent raw-protocol,
source/MMIO, finite-timing, token, traffic and saved-logit review. Total40 measured
CPU/FPGA pairs (80 measured requests),112 protocol rows including cold/warmup.
128-input FPGA request P5038.042542→24.061210s, TTFT26.519945→14.732242s,
throughput0.107939→0.162411tokens/s; CPU request P504.371389→4.384288s.
[Summary](evidence/llama-benchmark-complete01/summary.csv).
The original serial driver and its final child are absent and its terminal
record is retained. This supersedes earlier running/pending performance notes.
Larger context/longer generation remains a separate numerical gate.

## Finite extension launched

Frozen tools7104ff5e were transferred into a separate directory, archive SHA
checked, and the actual plan generated with all model-file/image hashes
validated. Real preflight recomputed both repeated pairs and verified runtime/
MMIO hashes with no device access. Operator-confirmed xdma0 still maps18:00.0
and was idle. The initial background command omitted `--execute` and performed
only another zero-device preflight; that record is retained, not overwritten.
The corrected execution uses `llama-extension-execution-attempt02.json/.log`,
with process1318677 observed in actual16-output software decode.
[Launch evidence](evidence/llama-extension-launch01/launch.json).

Matrix results are pending. Use the live process, log and per-case result
files when observing progress; an in-flight review JSON is not terminal proof.
The frozen tools and model runtime sources remain unchanged.

## First longer generation pair accepted

32-input/16-output CPU, software and FPGA trajectories now independently pass;
256 actual layer calls per trajectory, full/prefix logits bitwise equal, maximum
FPGA/CPU logit error0.00874329.
[Finite extension results](llama-extension-results.md). The driver continues
serially with fixed-date chat software then board verification.

## Chat16-output pair accepted and EOS boundary observed

The second longer-generation pair passes independent software/FPGA source,
logit and exact-traffic review. All16 tokens match; maximum logit error0.01970196.
[Chat details](llama-extension-results.md). The pinned model emits EOT at
generated token8, while the fixed-count benchmark continues to16. Keep this
numerical baseline distinct from EOS-aware generation; add framework-level
stop validation before claiming that client behavior.256-input verification
is now running, larger cases remain queued.

## 512-input pair accepted

The512-input/4-output actual FPGA full/prefix pair independently passes;
maximum logit error0.00885010 and all corresponding saved logits exactly equal.
Four planned longer-generation/context pairs are now checked;1024-input
verification is running. [Extension results](llama-extension-results.md).
