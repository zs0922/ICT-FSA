Current result: [six-case acceptance and retention decision](prepared-gqa-acceptance.md).
Earlier checkpoint sections below preserve their historical status.

# Candidate: vector Q/K packing and invocation-local GQA preparation

The expanded baseline completed using the frozen151 runtime at `e1516238`.
This local candidate does not alter RTL, bitstream, MMIO descriptors, task order,
DMA payload lengths, workspace layout or completion checks. It is not deployed
into the running baseline and no board speedup is claimed.

## Changes

- Q/K tile packing uses a reshape/permute to form all16-feature slices at once,
  replacing the Python slice loop and repeated Q reversal. Query reversal,
  positive-zero padding, signed zero and little-endian payload format are retained.
- Grouped attention validates all batch/head inputs before any I/O. Within each
  batch and invocation, shared K tile rows and V payloads are prepared once per
  KV head, then reused across its query heads. Q rows are prepared once per query
  block. No cache survives a call or crosses a batch; mutable model KV tensors
  therefore cannot accidentally reuse prior-call prepared contents.
- Descriptor validation, single-head public validation, poisoning and job limits
  are retained. Shared preparation time is charged to its first consumer; total
  grouped timing still includes it. This reduces host preparation only: K/V are
  still uploaded for each executed head/tile and the model KV cache remains on CPU.

## Software acceptance

All77 standard-attention Python tests pass, including three new tests that:

1. Compare device bytes exactly against the previous slice-loop algorithm across
   d16/d64/d128, tail/empty shapes, noncontiguous tensors and signed zero.
2. Check a two-batch GQA call prepares V once per KV head, compares every uploaded
   Q/K byte with the old algorithm, checks outputs through protocol emulation,
   then mutates K/V and repeats to detect stale caching.
3. Check empty KV and reject a NaN in a late head before any upload.

A local single-thread CPU packing microbenchmark for5×128 Q/K,20×200 timed calls
per version, measured median140.22us before and72.10us after. This is an exploratory
packing-only result with sequential version order, not randomized, not151 board
measurement, not model throughput. Raw samples and test logs are in
[evidence/host-prepared-gqa01](evidence/host-prepared-gqa01).

## Next acceptance

After preserving and reviewing the expanded frozen baseline, stage the candidate
in a separate runtime directory. Run the same independent attention gate, compare
all model outputs and counters, then repeat identical CPU/FPGA workload pairs.
Keep input/model/environment/bitstream fixed and retain both runtimes. Do not run
candidate board work concurrently with the baseline, and do not infer hardware
bubble reduction from faster Python packing.

## Staged serial board acceptance

The operator reconfirmed the original SA01 bitstream remains loaded on151.
Candidate source is frozen at `255c05b1`, deployed under
`/home/zhangsi/ICT-FSA/standard-attention-runtime-255c05b1`.
Runtime archive SHA256:
`087e6531b5c08d388fc587d924ac1305af68573376dbce12dd9280ea6ee82149`.
The model snapshots, package directory and bitstream directory are symlinks to
unchanged baseline assets. Python backend source is a separate extracted copy.

`candidate-after-baseline01.sh` waits for the baseline matrix exit-code file,
verifies candidate source checksums, then runs `run_candidate_after_baseline_v1.py`.
The source-controlled equivalent is `run_candidate_after_baseline.py`.
It checks all six completed baseline cases,28 samples each, token consistency,
per-layer XDMA labels and completed counts before constructing a candidate
transport. It stops for baseline failure or token divergence instead of running
an optimized experiment against an unaccepted comparison.

After this gate, it runs the existing eight-case board attention test and only
then the identical six-case candidate matrix, serially. Completed metrics go to
`candidate-matrix01-report`; raw outputs go to `candidate-matrix01` and
`candidate-acceptance01`. The terminal exit code and log are siblings
`candidate-after-baseline01.exit-code.txt` and `candidate-after-baseline01.log`.
No reset, automatic programming or retry is performed. The orchestration has
three tests covering success, failed baseline exit and divergent output tokens.

At deployment time the frozen Qwen128-input baseline was still running. Staging
and queueing this script are **not** candidate board acceptance or evidence of
speedup. Review outputs after completion, including all six numeric/provenance
records and the paired timing distributions; do not use only the exit code.

## Matched A/B report

After both complete matrices exist, use the read-only
`examples/standard_attention/compare_baseline_matrix.py` with `--baseline` and
`--candidate` pointing to their `matrix.json`, and a fresh `--out` directory.
It rejects incomplete, duplicate or reordered28-request protocols; mismatched
models, input/output lengths, prompts, bit hashes, dtype policy, thread count,
workspace and model-file hashes; and source changes outside `backend.py` and
`qk_layout.py`. Generated tokens, tile counts and transferred bytes must match
between versions. A rejected comparison requires review, not relabeling.

It reports old/new FPGA request and TTFT median ratios, generated-throughput ratio,
and native CPU median drift. Each ratio greater than1 means improved performance
only for that measured quantity and workload. Full baseline/candidate stage
statistics and numerical observations remain in comparison.json. Tests cover
provenance/source mismatches and duplicate sample rejection. An actual saved
28-request Qwen board dataset self-comparison returns exactly1 for all ratios.
The first matched host-path result is retained below; full-matrix acceptance is pending.

## Candidate board checkpoint

After all six frozen baseline cases completed, candidate255c05b1 passed eight independent attention cases on the unchanged standard-attention image (xdma0 / 0000:18:00.0). Saved outputs were independently checked against the FP64 reference and source hashes matched the candidate commit. [Retained evidence](evidence/prepared-gqa-board-attention01). This is attention correctness evidence; the six-case matched model benchmark is still running and no end-to-end speedup is accepted yet.

## First matched model case: provisional observation

Qwen3,5 input tokens and16 fixed generated tokens,10 measured requests/backend:

| Metric | Frozen baseline | Prepared-GQA candidate |
|---|---:|---:|
| FPGA request P50 (s) |13.691830|9.841828|
| FPGA generated tokens/s |1.170084|1.591224|
| FPGA TTFT P50 (s) |0.794474|0.623068|

Observed request-median speedup is1.3912x; throughput ratio is1.3599x. Native CPU request-median ratio is1.0971x, so temporal host variation is present. This is not an isolated causal estimate or acceptance of the full optimization matrix. The candidate remains slower than CPU for this case.

Strict matching checked all28 sample records (including warm/cold), source differences limited to backend.py/qk_layout.py, weights and software versions, prompts, tokens, dispatch counts and transferred bytes. Saved teacher-forced logits were independently recomputed; source hashes match255c05b1. [Evidence](evidence/prepared-gqa-qwen16). The other five cases remain pending at this checkpoint.

## Independently audit saved logits

Use a tools checkout containing `audit_saved_model_result.py` and a Python
with Torch. This is a read-only offline check and can run while board testing
continues; it does not instantiate a transport. Set `RESULT` to a **completed**
case directory, `TOOLS` to the tools checkout, and `SOURCE_REPO` to a local Git
repository containing the original source commit. Example for the candidate's
first Qwen case:

```bash
"$FSA_PYTHON" "$TOOLS/examples/standard_attention/audit_saved_model_result.py" \
  --result "$RESULT" --repo "$SOURCE_REPO" --commit 255c05b1 \
  --input-tokens 5 --output-tokens 16 \
  --out "$RESULT-independent-audit01.json"
```

For baseline use `--commit e1516238`; for other workloads provide their actual
input/output token counts from matrix.json. The fresh output file is created
exclusively and existing evidence is not overwritten. Saved tensors are loaded
with `weights_only=True`; all native, teacher-forced and free saved logits are checked against their selected token IDs, every reported logit error step is recomputed, and source
file hashes checked against Git, followed by dispatch and measurement accounting.
Mean-error reductions permit a small dtype-relative rounding tolerance because
CPU thread/reduction order can differ; maximum error and argmax are checked
separately. This verifies consistency, not a new language-quality threshold.

The tool was checked against actual candidate Qwen5→16 and baseline DeepSeek128→8
saved results. Negative checks reject a corrupted reported maximum error and
an incorrect source pin. Existing source/results and the live candidate are not
modified to add this tool.

## Second matched model case: Qwen32→8

| Metric | Frozen baseline | Prepared-GQA candidate |
|---|---:|---:|
| FPGA request P50 (s) |14.207747|10.238436|
| FPGA generated tokens/s |0.557325|0.782408|
| FPGA TTFT P50 (s) |2.804109|2.103417|

The observed request-median ratio is1.3877x and throughput ratio1.4039x.
All measured tokens and tile/byte counts match across versions; saved logits
and candidate source hashes independently pass the offline audit. Evidence:
[prepared-gqa-qwen32](evidence/prepared-gqa-qwen32).
Native CPU baseline/candidate request ratio is0.8052x (candidate session CPU
was slower), unlike the first case's faster CPU session. Host variability is
therefore material; do not treat these sequential A/B ratios as a universal or
purely causal speedup. Remaining cases and stage breakdowns must be reviewed.

## Stage attribution from the first two completed cases

P50 of per-request summed head timers (seconds); these are observed host times,
not device cycle counts. See [derived data and input hashes](evidence/prepared-gqa-stage-interim01).

| Case / stage | Baseline | Candidate |
|---|---:|---:|
| Qwen5→16 preparation |4.704783|1.388721|
| Qwen5→16 control submission |1.895161|1.945477|
| Qwen5→16 completion polling |1.620263|1.625782|
| Qwen5→16 summed head total |10.012399|6.670704|
| Qwen5→16 outside-head grouped overhead |0.426267|0.440634|
| Qwen32→8 preparation |5.109652|0.993271|
| Qwen32→8 control submission |2.399828|2.440449|
| Qwen32→8 completion polling |2.035343|2.027622|
| Qwen32→8 summed head total |11.414270|7.124813|
| Qwen32→8 outside-head grouped overhead |0.417566|0.352964|

The reduced preparation agrees with the code changes; stable submission/polling
and equal tile/byte counts do not support a hardware arithmetic or bubble claim.
Grouped timers include up-front all-head validation, result stacking and loop
bookkeeping outside individual head timers. The outside-head value is calculated
per request before taking its median, not by subtracting independently computed
medians. Whole-request time additionally includes other model operations and
adapter work. Stage medians must not be summed as though they were one request.
The two sessions exhibit CPU drift; full-matrix review is still pending.

## Third matched model case: Qwen128→8

| Metric | Frozen baseline | Candidate |
|---|---:|---:|
| Request P50 (s) |68.620368|37.556032|
| Generated tokens/s |0.122925|0.211787|
| TTFT P50 (s) |32.708293|18.831767|
| prepare_seconds P50 (s) |26.677005|2.228489|
| control_submit_seconds P50 (s) |14.674365|13.114708|
| control_wait_seconds P50 (s) |10.625318|10.395894|

Observed request-median speedup1.8271x, throughput ratio1.7229x; native CPU median ratio1.0627x. All28 records match protocol, token IDs and tile/byte counts across versions. Saved native/teacher/free logits and source hashes independently pass. [Evidence](evidence/prepared-gqa-qwen128). Qwen three-case measurement is complete; the DeepSeek candidate cases remain pending at this checkpoint. FPGA remains slower than native CPU; no hardware cycle/bubble improvement is claimed.

## Fourth matched model case: DeepSeek6→16

| Metric | Frozen baseline | Candidate |
|---|---:|---:|
| Request P50 (s) |14.626352|10.441495|
| Generated tokens/s |1.071384|1.457732|
| TTFT P50 (s) |1.106948|0.855678|

Observed request-median ratio1.4008x, throughput ratio1.3606x; native CPU ratio
1.1108x again indicates session variation. All28 sample records match protocol,
tokens, tiles and transferred bytes across versions. All saved native/teacher/
free logits and source hashes pass independent audit. Evidence:
[prepared-gqa-deepseek16](evidence/prepared-gqa-deepseek16). Four of six candidate
cases are now complete; DeepSeek32/128 remain pending. No final full-matrix or
hardware-cycle performance claim is made.

## Fifth matched model case: DeepSeek32→8

| Metric | Frozen baseline | Candidate |
|---|---:|---:|
| Request P50 (s) |14.697933|10.476858|
| Generated tokens/s |0.536896|0.759534|
| TTFT P50 (s) |4.047707|3.101561|

Observed request-median ratio1.4029x, throughput ratio1.4147x, native CPU ratio
0.9228x. All28 protocol records, tokens, tile/byte counts and independent saved
logit/source checks pass. Evidence: [prepared-gqa-deepseek32](evidence/prepared-gqa-deepseek32).
Five of six candidate cases completed; DeepSeek128 remains pending at this
checkpoint. Session variability and slower-than-CPU end-to-end performance still
apply; no overall optimization acceptance is inferred from a partial matrix.
