# Prospective causal-prefix scheduling change

Status: opt-in host prototype with software and bounded real-RTL checks passed.
The running255c05b1 backend and bitstream are unchanged. Board/model acceptance
and speedup measurement for the prefix candidate remain pending.

Current `backend.py` packs/submits every Q-block × KV-block pair, then marks the
last block using full KV length. `descriptor.py` and the RTL controller enforce
`last_tile == (key_base +16 >= kv_length)` and stable kv_length within a context.
Simply skipping masked-future descriptors would therefore fail completion or
violate the accepted protocol.

For a causal Q block beginning at local row qi with r valid rows, all query
positions are at most `query_start + qi + r -1`. A candidate may describe only
`effective_kv_length = min(full_kv_length, query_start + qi + r)` for that block,
start a fresh context at key0 and end at that effective length. Causal mask
checks within the final partial block remain necessary. The context's length
must stay constant until its final successful completion. Noncausal execution
must retain full KV length. Empty KV still needs the defined zero-output task.

The standalone `test_causal_prefix_contract.py` passed15 shape/dimension cases:
d16/64/128, prefill tails, nonzero query offsets, query positions beyond available
KV,1024-KV decode and empty KV. Independently computed FP64 full-mask results
match prefix-trimmed block results at1e-12; every constructed descriptor sequence
passes current host protocol validation. This does not exercise RTL PWL softmax,
finite-precision recurrence or real MMIO. Those remain required before adoption.

Predicted task counts for Qwen28 layers ×16 Q heads, four generated tokens:

| Input tokens | Current tiles/trajectory | Prefix candidate tiles/trajectory | Reduction |
|---|---:|---:|---:|
|256|137,536|83,776|39.09%|
|512|503,104|280,896|44.17%|
|1024|1,922,368|1,019,200|46.98%|

These are schedule counts, not speedup predictions. Decode at the end of the KV
cache has no future blocks to omit. The current work still uploads data per head,
so persistent on-device KV and batched descriptors are separate larger changes.

After the frozen full-grid context suite completes, implement this as a distinct
host candidate, preserving full-input validation before I/O and per-invocation
cache lifetime. Compare emulated protocol/results first, then captured RTL
recurrence with full-grid outputs, then serial board attention and actual model
trajectories. Update expected counts deliberately; do not loosen the existing
strict A/B comparator that requires equal traffic for the prepared-GQA change.
Keep baseline results and report the changed workload separately. If removing
all-masked tail tiles changes finite-precision outputs, investigate it before
acceptance rather than assuming mathematical equality proves RTL equality.

## Local opt-in prototype, not deployed

`AttentionBackend(..., causal_prefix=True)` now selects the candidate schedule;
the default isFalse. The current151 runtime remains frozen at255c05b1 and is not
changed. This first prototype still validates and pre-packs all input tiles, then
filters the submission list. It therefore preserves rejection of invalid values
in masked-future inputs; it primarily targets dispatch/DMA/compute count, not
all possible packing savings. Each Q context uses a fixed effective KV length
and a matching final descriptor. Noncausal calls retain the full grid. Grouped
job-ID admission remains conservatively based on the original full-grid count.

All92 standard-attention Python tests pass, including new comparisons over30
single-head schedules (three dimensions, five length/offset cases, both causal
modes), GQA with two batches/shared KV heads, input mutation across calls and
invalid values in omitted future data. Existing fault-poison checks also pass.
The captured log includes the existing Transformers eager sliding-window warning
from software fixtures; no sliding-window support is claimed.
[Software evidence](evidence/causal-prefix-software01).

Required next gates remain actual RTL recurrence equivalence and separate board
attention/model results. Mathematical/software agreement does not certify the
finite-precision all-masked-tail behavior of the hardware. Do not enable this
option in the ongoing frozen context suite or mix its lower traffic counts into
the earlier prepared-GQA A/B comparison.

## Frozen real-RTL schedule comparison

The new `run_causal_prefix_attention.sh` runner executed against the unchanged
`/tmp/fsa-package-pv-bank-swap01` package. It reuses the real AXI control/memory
fixture, sliced arithmetic/PWL/normalization oracle, stalled response handling
and output memory checks. Full-grid and prefix tasks execute consecutively with
fresh contexts and identical query/key/value operands, then compare every final
output word bit-for-bit. No reset is inserted between the paired tasks.

All18 pairs pass (d16/64/128 × six shapes: early full block, one-row tail,
nonzero offset, decode, empty KV, KV shorter than query position). There are36
final tasks,57 full-grid tiles and36 prefix tiles,773408 cycles. Worst independent
true-exp mixed/absolute error is3.72795083e-05. Source/package checksums passed
before and after execution. Verilator5.020 and GCC version are recorded in the
[evidence](evidence/causal-prefix-rtl01). Simulation exit code0.

This is bounded actual RTL evidence, not a general formal equivalence proof and
not real board/model acceptance. The host flag remains opt-in and is not deployed
to the running full-grid context suite. Next requires separate board attention
and model checks after that suite releases the device, with updated expected
counts and a retained full-grid comparison.

```bash
bash prototypes/standard_attention/run_causal_prefix_attention.sh "$VERIFIED_RTL_PACKAGE"
```

Use the same verified bank-swap package or reproduce it from its pinned physical
source. Earlier packages or a host-only source pin do not identify the RTL used.

## Explicit runner mode for the next isolated experiment

`run_board_attention.py` and `run_pretrained_fpga.py` now accept
`--causal-prefix`, default off, and retain the selected mode in provenance.
The attention checker derives prefix task counts only when explicitly asked;
otherwise it still requires full-grid counts. The prior prepared-GQA comparator
must not be used to certify this changed-traffic experiment.

All94 Python tests pass. New checks reject prefix counts in full-grid mode and
exercise a random two-layer Qwen3 fixture (d128,4 Q/2 KV heads) through17-token
prefill plus two cached decode steps. Software-emulated full/prefix logits agree,
with64 versus56 completed tiles. This fixture is neither pretrained-model nor
board evidence. [Regression record](evidence/causal-prefix-runner01).

The deployed runtime255c05b1 remains unchanged and does not use this new flag.
After the frozen context suite completes, stage a separate source-pinned runtime
and run the independent eight-case attention gate with the flag, then actual
model checks. Keep all baseline assets/results and use fresh output directories.
No automatic programming is needed or authorized for this host-only experiment.

## Independent paired board gate

After the full-grid context suite releases the device, use a separate pinned
runtime to run `run_board_attention.py` twice, first without the flag and then
with `--causal-prefix`, keeping the same source, image, workspace and inputs.
Use distinct output directories and stop immediately on failure; do not reset or
retry automatically. Then run:

```bash
python examples/standard_attention/compare_prefix_attention.py \
  --full "$FULL_ATTENTION_OUT" --prefix "$PREFIX_ATTENTION_OUT"
```

The read-only comparator checks input hashes, identical source/image/device
provenance, all eight case identities, real-XDMA labels, each schedule's exact
submitted/completed counts and independently recalculated numerical error. It
requires equal full/prefix outputs. A difference fails this gate and must be
investigated, even if both outputs individually meet the approximation limit.
This gate does not measure speedup or certify pretrained-model trajectories.
Synthetic corruption tests verify rejection of wrong mode/source/device,
incomplete dispatch and changed outputs; these fixtures are not board evidence.

## Paired pretrained-model trajectory gate

Once the paired attention gate passes, run each pinned pretrained model first
without and then with `--causal-prefix` using the same isolated source revision,
model snapshot, prompt, thread count and device. Preserve teacher-forced and free
trajectories and their logits in separate fresh result directories. Then run:

```bash
python examples/standard_attention/compare_prefix_model.py \
  --full "$FULL_MODEL_OUT" --prefix "$PREFIX_MODEL_OUT"
```

The comparator requires identical complete provenance except the explicitly
selected schedule, known Qwen3/DeepSeek-Qwen revision, the same prompt token IDs,
complete real-XDMA dispatches and schedule-derived counts/bytes. Both trajectories
must independently match native CPU token IDs. Full and prefix saved native,
teacher-forced and free logits must also be exactly equal for this initial gate;
any difference stops acceptance and requires numerical investigation. It does not
silently relax tolerances or equate matching token IDs with unchanged logits.

`prefix_budget` accounts for triangular prefill blocks and all subsequent cached
decode blocks, including nonmultiple-of16 prompts. Downloads stay unchanged.
The budget is specific to the current28-layer d128 target configurations, not a
universal model estimator. Tests cover known256/512/1024 predictions,17-token
prefill, malformed sizes and corrupt schedule/source/model/token/count/logit
artifacts. Synthetic fixtures provide checker tests only, not model evidence.

This is a correctness gate with `performance_acceptance=false`. Repeated timing
acceptance still requires cold/warm/measured protocol and matching workload;
existing prepared-GQA equal-traffic comparisons cannot certify this experiment.
The frozen ongoing context suite is not modified by these local additions.

## Isolated151 candidate staged, not board-tested

Host source `cb5c4d3f83d62717ed7e54c4893ad44bea823a0e` is staged at
`/home/zhangsi/ICT-FSA/standard-attention-runtime-cb5c4d3f`. The65 archived source
files match their source manifest; archive SHA256 is
`72166cf24b6ca1b7cd49ec3e87c3c9ad3de70a178e90841d85948d567e74e768`.
[Staging evidence](evidence/causal-prefix-staging01) records no device access and
no hardware test started. Pinned model/package/image assets are read through
symlinks to the existinge1516238 runtime, not downloaded or overwritten.
The active255c05b1 long-context process and its results remain unchanged.

This candidate also includes the catchable-interruption fix documented in
exception-reset-coverage.md. For the next paired gate, both the full-grid and
prefix runs must use this samecb5c4d3f source. Old255c05b1 results are preserved as
historical baseline but cannot satisfy the same-source prefix comparator.
Neither a successful archive transfer nor the local105-test software regression
constitutes acceptance of this candidate on the board.

After the context suite finishes and its results are reviewed, run the eight
attention cases in full-grid mode, then prefix mode, then their read-only paired
comparison. Stop on any failure. Only after that gate passes proceed to actual
Qwen3 and DeepSeek-Qwen paired trajectories with identical prompts of at least32
input tokens to exercise omitted future blocks. Retain per-step logits and
complete counts. Repeated timing comparisons follow numerical acceptance; no
inferred speedup from the task-count reduction is reported.

## Repeated timing acceptance after numerical gates

`compare_prefix_benchmark.py` is a read-only checker for the new schedule's
performance experiment. It does not weaken or replace the earlier prepared-GQA
comparator. After board attention and model numerical gates, collect both modes
from the same source with `--benchmark-pairs 10 --benchmark-warmups 3`, unchanged
prompt/model/device/thread/numeric policy, and separate output directories.
Then use a tools checkout containing this checker (it need not replace the
frozen execution runtime):

```bash
"$FSA_PYTHON" "$TOOLS/examples/standard_attention/compare_prefix_benchmark.py" \
  --full "$FULL_MODEL_BENCHMARK" --prefix "$PREFIX_MODEL_BENCHMARK"
```

It first requires the saved full/prefix numerical trajectory gate. For all28
sample rows per mode it verifies exact cold/warm/measured ordering, complete
tokens and timing intervals, finite positive times and matching TTFT+ITL/request
boundaries. Every FPGA sample must meet its own expected full-grid or triangular
schedule and summed per-call byte counts; each call must be real XDMA and complete.
Native samples must contain no backend calls. Both within-pair and cross-mode
token IDs must match. Missing, failed or divergent rows are rejected.

The report retains cold timings and all measured latency/throughput statistics,
median request/TTFT ratios and native-CPU session drift. It explicitly reports
no hardware-cycle/bubble measurement. Ten-pair tail percentiles are descriptive,
not tail-SLA evidence. The checker does not assert the candidate is faster: a
valid ratio below1 must be reported as a regression.

All106 software tests pass, including synthetic corruptions for missing rows,
nonfinite/inconsistent times, token count/divergence, wrong byte accounting,
software labels and unexpected native backend calls. [Test evidence](evidence/prefix-benchmark-checker01).
No prefix board timing run has been performed at this checkpoint.

## Actual paired attention board gate completed

After the full six-case context suite exited0, its old processes were confirmed
absent. Candidatecb5c4d3f's65 source hashes, bit file SHA and explicitxdma0/BDF mapping
were checked again; the operator's loaded-image assertion remains the basis for
image identity, not a cryptographic readback. Both eight-case suites then completed
on the unchanged image, full-grid first and prefix second, with no reset/retry.

Full-grid24 tiles and prefix21 tiles all complete. Every corresponding saved output
is equal. Worst independent FP64 mixed error is5.529699268329374e-06 in both modes.
Each d16/64/128 prefill-tail case drops4→3 tiles; decode, noncausal unequal lengths
and empty KV retain3/2/1 tiles as appropriate. The local independent comparison
matches the remote report, and executed source/MMIO hashes matchcb5c4d3f.
[Raw paired evidence](evidence/prefix-board-attention01) includes inputs, outputs,
records, source provenance, commands and preflight checks.

This establishes the eight-case normal board attention gate for the staged host
candidate, including the interruption-fix revision's normal path. It is not real
physical-fault recovery, pretrained-model or performance acceptance. Next run
same-source Qwen3/DeepSeek32/128-token paired model trajectories and retain saved
logits before repeated timing. The historical staging-only notes above describe
that earlier checkpoint and do not override this measured result.

## Paired model trajectories started after board attention review

The eight attention cases were independently rechecked locally before launch.
The frozen [model plan/driver](evidence/prefix-model-plan01) now runs on151 under
runtimecb5c4d3f: Qwen3 and DeepSeek-Qwen,32 and128 exact input tokens, four output
tokens, full-grid then prefix for each pair. There are eight model processes
executed serially. No repeated timing protocol is enabled yet. Each pair must
pass `compare_prefix_model.py` before the next workload starts; child failure,
wrong input length or comparison failure stops execution without retry/reset.

Runtime records: `model-prefix-pairs01/plan.json`, per-run logs/exit codes and
results, paired comparison JSONs, `model-prefix-pairs01.log` and PID file. The
final `model-prefix-pairs01/completed.json` exists only after all four pairs pass.
This launch record is not a model numerical/performance pass. No existing runtime
source, baseline output or bitstream was overwritten, and no programming occurred.

## Four actual paired model cases independently checked

All eight model processes exited0, four pair checks passed, and the serial parent
terminated. Independent local review reran the pair checker, verified executed
source/MMIO hashes againstcb5c4d3f and recomputed saved same-context mean errors.
For Qwen3 and DeepSeek-Qwen at32 and128 inputs with four generated tokens, all
native/teacher/free token IDs agree; full-grid/prefix saved logits are exactly
equal. Both schedules complete112 layer attention calls per trajectory.

| Model | Input→output | Full tiles | Prefix tiles | Full/prefix max logit abs vs CPU |
|---|---:|---:|---:|---:|
| Qwen3 |32→4|5824|5376|0.00910759|
| Qwen3 |128→4|40768|28224|0.01264381|
| DeepSeek-Qwen |32→4|4368|4032|0.01533413|
| DeepSeek-Qwen |128→4|30576|21168|0.00837612|

Upload totals decrease exactly with the removed tiles; output-download totals
remain equal. No reset, programming or fallback occurred. Raw compressed
summaries/calls/provenance and logit hashes are retained under the four
`evidence/prefix-model-*-out4` directories, linked by
[the complete summary](evidence/prefix-model-pairs-complete01/summary.json).
These bounded numerical passes are not a repeated speedup measurement and do not
certify prefix1024, broad model quality or physical recovery. Keep the flag opt-in.

The new repeated benchmark validator also accepted all168 retained full-grid
sample records from the earlier six-case255c05b1 measurements. This checks its
compatibility with real records but is not new prefix performance evidence.
Next collect independent paired10-repeat timing records for these four workloads,
using the samecb5c4d3f source in both modes and preserving CPU session drift.

## First repeated performance pair (remaining three pending)

Qwen3 input32/output4 on cb5c4d3f completed both full/prefix schedules with
three warmups and ten measured CPU/FPGA pairs, plus cold samples and saved-logit
trajectories. Independent local recomputation agrees with the remote checker;
source and MMIO hashes match the frozen commit. All measured tokens match and
saved full/prefix logits are exactly equal. [Raw compressed records and comparison](evidence/prefix-benchmark-qwen3-in32/comparison.json).

| Metric | Full grid | Causal prefix |
|---|---:|---:|
| Request P50 seconds |5.587071|5.221177|
| TTFT P50 seconds |2.176920|1.855730|
| Generated tokens/s |0.699333|0.759517|

Observed request speedup1.070x, TTFT speedup1.173x, throughput ratio1.086x.
The native CPU median ratio was1.0424, so session drift is material relative to
this modest change. This is one short-context workload, not evidence of an
all-model or long-context speedup. No hardware-cycle or bubble measurement is
available. Keep the opt-in flag and wait for the other three repeated pairs
before a matrix-level retention decision.


## Two additional repeated pairs independently checked

The Qwen128→4 and DeepSeek32→4 pairs each complete the same cold/3-warm/10-pair
protocol. Local comparison recomputation exactly matches remote reports; source
and MMIO hashes match cb5c4d3f, all measured token comparisons pass, and saved
full/prefix native/teacher/free logits are equal.

| Workload | Request P50 full→prefix s | TTFT P50 full→prefix s | Generated tokens/s full→prefix | CPU median ratio full/prefix |
|---|---:|---:|---:|---:|
|Qwen128→4|27.066409→20.437430|19.073784→12.089088|0.142025→0.190291|0.991863|
|DeepSeek32→4|6.243650→5.968063|3.080200→2.933831|0.650224→0.663423|0.993756|

Qwen128 request speedup is1.324x and TTFT1.578x; DeepSeek32 request speedup
is1.046x and TTFT1.050x. These measured workloads differ in size and model;
do not combine them into a universal speedup. Full-matrix acceptance still
awaits DeepSeek128. Raw evidence: [Qwen128](evidence/prefix-benchmark-qwen3-in128/comparison.json),
[DeepSeek32](evidence/prefix-benchmark-deepseek-qwen-in32/comparison.json).


## Complete repeated matrix accepted

All four pairs now pass independent review. The staged partial results above are superseded by the [complete acceptance report](prefix-performance-acceptance.md). Prefix remains opt-in; long-context and diverse-prompt board coverage are separate next steps.
