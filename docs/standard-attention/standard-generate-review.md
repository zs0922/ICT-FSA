# EOS-aware standard generation client

Fixed-token measurements remain immutable. A separate client now calls actual
Transformers4.51.3 `model.generate()` with explicit greedy decoding, one beam,
model-owned cache, pinned EOS IDs and an output upper bound. The caller passes
an all-visible input attention mask so an EOS/pad-valued token within valid
chat role markers is not treated as input padding. No beam/sampling/padded
batch/serving support is claimed.

`standard_generate.py` validates CPU int64 batch1 input and EOS IDs, retains
raw per-step logits, verifies selected greedy tokens, and checks termination
is either the first newly generated EOS or the maximum new-token bound.
Input-prefix preservation and finite logits are required. The model remains
responsible for projections, RoPE, MLP, output head and KV cache.

`run_pretrained_generate.py` is an explicit `--mode software` or `--mode fpga`
entry. It pins existing model locks, framework and numeric policy, runs native
CPU then the selected attention backend, and records actual generated count
and layer dispatches. Software mode opens no XDMA device. FPGA mode requires
operator-confirmed image SHA, explicit device/BDF/MMIO and exclusive ownership;
it never programs/resets/retries/falls back. Divergence raises and preserves
evidence. Possible device access is recorded before transport open.

Five targeted tests pass: EOS-first and max-bound GenerationMixin fixtures,
invalid input rejection, existing random Llama d64 cache dispatch and adapter
rejection/lifecycle checks. [Evidence](evidence/standard-generate-unit01/review.json).
This does not yet prove real-weight software or physical FPGA generate()
acceptance. The old fixed16-token chat emitted EOT at token8; this client
should independently establish the stop rather than truncating saved outputs.

## Reproduce software check

Use a separate checkout/runtime containing these new sources; the previous
frozen model runtime and tools do not contain this client. Set `GEN_SOURCE` to
that checkout, use the existing locked Torch/Transformers environment and model
snapshot from [Llama reproduction](llama-instruct-reproduction.md).

```bash
"$PY" -u "$GEN_SOURCE/examples/standard_attention/run_pretrained_generate.py" \
  --mode software --model llama-instruct --snapshot "$SNAP" \
  --chat-template --max-new-tokens 16 --threads 4 \
  --out "$GEN_SOURCE/software-generate-chat-FRESH-NAME"
```

Preserve provenance, calls, summary and raw logits. Compare complete generated
IDs, stop reason/EOS, actual dispatch count and finite saved logits. Counts
are16 layers times actual generated tokens, not the configured upper bound.

For actual FPGA, use another fresh output:

```bash
"$PY" -u "$GEN_SOURCE/examples/standard_attention/run_pretrained_generate.py" \
  --mode fpga --model llama-instruct --snapshot "$SNAP" \
  --chat-template --max-new-tokens 16 --threads 4 \
  --out "$GEN_SOURCE/fpga-generate-chat-FRESH-NAME" \
  --reference-result "$GEN_SOURCE/software-generate-chat-FRESH-NAME" \
  --bitstream "$BIT" \
  --confirm-loaded-bit-sha256 91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43 \
  --exclusive-device-and-workspace --device xdma0 --bdf 0000:18:00.0 \
  --mmio-module "$GEN_SOURCE/generators/fsa/python/fsa/xdma_mmio.py"
```

Wait for the current matrix's actual process to exit and check device mapping/
idle ownership before any FPGA launch. One-shot wall timing includes helper
configuration and retained-logit validation, excludes model load/tokenization,
and is not comparable to the fixed-token repeated request timer. No hardware
cycles/bubble, TTFT/ITL or repeated performance claim is made by this client.

## Actual Llama software acceptance

Frozen source86146a10 is deployed separately at
`/home/zhangsi/ICT-FSA/standard-attention-generate-86146a10`.
`software-chat-generate-attempt01` uses the pinned Instruct weights, fixed-date
chat template, output upper bound16 and actual GenerationMixin. Native CPU
and protocol-emulated backend both emit
`[791,6864,315,9822,374,12366,13,128009]` and stop at token8 with reason `eos`.
The text is `The capital of France is Paris.` followed by EOT. No subsequent
assistant-header continuation occurs in this EOS-aware call.

All raw logits/argmax/EOS/source hashes were independently checked.128 model
attention dispatches and17,408 completed emulated tiles match8 generated tokens;
FPGA calls are zero. Maximum native/backend logit difference0.01149654.
[Evidence](evidence/standard-generate-llama-software01/review.json).
Actual tensors remain on151; compressed records and tensor hashes are archived.
The complete source archive and emulated-transport file hash were also checked
after completion against the frozen source.

This software run overlapped the separate512-token board numerical matrix
after repeated performance measurement had completed. Its wall times are not
a fair performance comparison and cannot be substituted into fixed-token tables.
Actual FPGA `generate()` remains pending until that matrix releases the device.

## Artifact-write and cleanup failure path

A source audit found that sequential artifact writes in the new client's
`finally` could skip transport close if `torch.save` or JSON output failed.
The corrected source attempts logits/calls retention and transport close
independently, records artifact/close errors, and writes final summary last.
A primary model/transport exception remains the propagated error; secondary
retention/close failures are attached as notes. With no primary error, the
first retention/close error is raised. Catchable interruption follows the same
cleanup path. Possible device access prevents workspace reuse after failure.

Five targeted tests pass, including mock storage/close failures and reduced
GenerationMixin EOS behavior. [Review](evidence/standard-generate-cleanup01/review.json).
Close is only attempted; close failure is reported and no claim of all physical
resources being released follows. Closing descriptors does not cancel DMA or
prove fabric/HBM quiescence. The already completed86146a10 software record
remains retained under its original source pin; no running source was replaced.

After the cleanup correction, the complete host software suite passes120 tests
in14.924s. The final suite also checks the conservative workspace-reuse marker
after an artifact error with possible device access. This software result does
not certify physical quiescence or upgrade the earlier86146a10 model run.

## Native reference discrepancy retained for investigation

After the cleanup-only55db7490 change, a fresh real-weight software run retained
the same eight selected tokens/EOS and bitwise-equal emulated-backend logits,
but its native eager reference differs from86146a10 by up to0.00242805.
Common provenance/model files/prompt tokens match; only the client source
hash differs (cleanup code). A proposed cross-run bitwise check failed; no
tolerance was relaxed and the result was not replaced.

A separate same-model CPU probe performed three4-thread calls (including after
a1-thread call): all three reproduce the old native logits bitwise. The1-thread
call differs by at most0.00002861, so changing thread count alone does not
explain the observed larger discrepancy.
[Raw records, probe and review](evidence/standard-generate-native-difference01/review.json).
The same frozen55db7490 client is now rerun into `software-chat-generate-attempt02`.
Cause and cross-process native reproducibility remain unverified. This does
not change the archived fixed-token measurements or certify a new FPGA client.

## Same-source repeat result

`55db7490/software-chat-generate-attempt02` completed with eight EOS-terminated
tokens,128 software dispatches and17,408 emulated tiles. Both native and
backend saved logits are bitwise equal to the earlier86146a10 run.
[Independent review](evidence/standard-generate-native-repeat02/review.json).
The first55db7490 run's CPU difference remains retained and unexplained;
this repeat does not establish universal cross-process determinism. No
tolerance was relaxed and no record was replaced. Before actual FPGA
`generate()` acceptance, add a strict CPU reference-consistency gate that
can stop before device open if this discrepancy recurs.

## Strict native reference gate

The updated client now executes two fresh-cache native CPU generations before
any backend constructor. It records both logits, exact token/stop metadata and
per-step bitwise comparison. Any mismatch fails with `device_access_possible=false`
and retains both results; it does not choose the better run or retry.

FPGA mode additionally requires `--reference-result` pointing to a completed
software-mode result from the new client. The reference must itself have
matching saved native repeats and matching emulated output. Current model files,
framework versions, threads/CPU flags, prompt/template/date, numeric policy and
shared computation source hashes must match. Actual current native logits must
be bitwise equal to that reference before device open. No tolerance is used.
The three reference-file SHA256 values are retained on a successful check.

Older86146a10/55db7490 results remain historical evidence, but lack the new
repeat-validation fields. Generate a new reference with the current software
command; never add success fields to an old JSON file. CPU execution metadata
now records actual intra/inter-op threads, float32 matmul precision, mkldnn,
deterministic-algorithm setting and CPU capability. These do not claim a cause
for the retained earlier outlier; the gate prevents its silent attribution
to FPGA arithmetic if it recurs.

Four new test methods cover exact-delta/dtype/shape/NaN rejection, metadata and
saved-reference corruption, stopping before all backend constructors on repeat
drift, and requiring a reference before FPGA input/device loading. The complete
host suite passes124 tests in14.786s.
[Review](evidence/generate-native-guard01/review.json). Real-weight acceptance
of this new gate and actual FPGA generate() remain pending.

## New strict reference accepted; deferred FPGA execution

Source `a5374b15` is frozen separately in
`/home/zhangsi/ICT-FSA/standard-attention-generate-a5374b15`.
`software-chat-reference-attempt01` now passes real-weight double-native
bitwise validation and software EOS generation: eight tokens ending128009,
128 software attention calls,17,408 emulated tiles. Its saved source/model
hashes, repeated raw logits, argmax and strict reference-loader acceptance
were independently checked. [Reference evidence](evidence/generate-native-reference01/review.json).
The earlier outlier is retained; its cause is not claimed resolved.

A frozen deferred worker (observed PID1360813) waits for the **actual** matrix
process1318677 to exit. It checks PID start identity and unchanged host boot,
requires the matrix's five-pair terminal state, recomputes all paired saved
logit/traffic/source checks, checks reference hashes, device mapping/idle and
image/MMIO file hashes. Only then may it invoke full/prefix FPGA `generate()`.
Each model call still performs its own double-native and pinned-reference gate
before device open. Any error stops without retry/reset/programming.
[Driver and launch evidence](evidence/generate-after-matrix-driver01/launch.json).

Checkpoint observation: worker `waiting_for_matrix`, possible device access false;
1024-token full-grid child1347262 has completed and prefix child1379408 is live. This is scheduled work, not FPGA
`generate()` acceptance. Report/log are `after-matrix-generate01.json/.log` in
that new client directory. Creating `after-matrix-generate01.cancel` stops
before the next board call (a running model call is allowed to finish); it
does not cancel outstanding DMA. The driver source is frozen while running.

## Recheck saved generation evidence

`audit_generated_result.py` is a read-only auditor in the current source tools;
it was added after the frozena5374b15 model archive. Use a separate checkout
containing it (`AUDIT_TOOLS`). `REPO` must contain the local Git object for
`a5374b15`; archive-only runtimes do not have Git history. Audit on the control
checkout or transfer a Git bundle rather than expecting an unpushed commit on
GitHub. Copy the result's provenance/summary/calls JSON and raw `logits.pt` into
a new local directory. For FPGA audits also copy the software reference's
provenance/summary/logits files without changing them.

```bash
"$PY" "$AUDIT_TOOLS/examples/standard_attention/audit_generated_result.py" \
  --result "$MODEL_RESULT" --repo "$REPO" --commit a5374b15 \
  --out "$WORK/software-generate-audit-FRESH-NAME.json"
# FPGA result additionally requires the preserved local software reference copy:
"$PY" "$AUDIT_TOOLS/examples/standard_attention/audit_generated_result.py" \
  --result "$FPGA_RESULT" --repo "$REPO" --commit a5374b15 \
  --reference-result "$NATIVE_REFERENCE_COPY" \
  --out "$WORK/fpga-generate-audit-FRESH-NAME.json"
```

The auditor verifies runtime/model/MMIO source identities against Git, raw
finite logits/argmax, exact native repeats, EOS or configured output-bound
termination, per-layer query/cache progression and every head's schedule,
tiles/output blocks/upload/download bytes. Equal aggregate counts cannot hide
unbalanced heads. It recomputes logit errors (mean-reduction comparison allows
8×float32 machine epsilon relative for audit-thread reduction order only). This is not an
FPGA arithmetic tolerance change. FPGA audit independently reloads the local
reference copy and compares all three file fingerprints to the run's record.

Three test methods cover saved-record corruption/head imbalance and mocked
Git/reference/MMIO wrapper branches. The real software reference passes the
auditor:45 inputs,8 EOS-terminated outputs,128 layer calls,17,408 emulated
tiles,5120 output blocks. [Evidence](evidence/generated-result-audit01/review.json).
No hardware image authentication, physical recovery or broad model-quality
claim follows from this evidence audit.

## Complete source-manifest requirement

The auditor now requires the exact generate-runner implementation list plus
the selected model lock before checking hashes. Previously iterating only the
provided entries could accept a record with missing source entries. Missing,
empty and extra-entry corruption cases are now rejected; the actual a5374b15
software reference still passes. The complete host suite passes127 tests
in13.989s. [Review](evidence/generate-manifest-completeness01/review.json).
This updates only the independent local auditor, not the frozen live model
client, its source hashes or any historical result.

## Actual FPGA EOS acceptance

The deferred worker completed both modes and exited successfully. Independent
local source/model/MMIO/reference fingerprints, saved native repeats, EOS,
per-layer/head traffic and raw logits audits pass for both results.
[Pair evidence](evidence/llama-eos-fpga-pair01/comparison.json).
Sourcea5374b15, pinned45-token Llama Instruct chat input, maximum16 new tokens:
CPU and FPGA both emit `[791,6864,315,9822,374,12366,13,128009]` and stop at
new token8 EOT. Each mode completes128 layer attention calls and5120 output
blocks. Corresponding full/prefix native/native-repeat/backend logits are
bitwise equal. Maximum FPGA/native logit error0.01172972.

| Mode | Completed tiles | Upload bytes | Download bytes |
|---|---:|---:|---:|
| Full | 17,408 | 142,606,336 | 20,971,520 |
| Prefix | 15,872 | 130,023,424 | 20,971,520 |

These are actual FPGA outputs fed back into model.generate(), with no fallback.
The worker and all model children have exited. This is one-prompt numerical/EOS
acceptance; it does not establish repeated generate performance, broad answer
quality or physical reset/quiescence. Historical pending observations and
software-only records above retain their original checkpoint scope.
