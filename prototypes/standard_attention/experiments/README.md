# PV feature interleaving: executable scheduling model

This directory contains an analytical model and an isolated RTL candidate. No
production RTL, board image, PnR input, FP32 arithmetic implementation or existing
test result is modified. The model predicts a schedule under explicit port
assumptions; it does not measure speedup. The separate RTL test below validates
functional issue/return timing, not physical implementability or board speedup.

Run from the repository root, using a fresh output directory:

```bash
python3 -m unittest discover -s prototypes/standard_attention/experiments -p 'test_*.py' -v
python3 prototypes/standard_attention/experiments/pv_feature_schedule.py --out /tmp/pv-feature-schedule-attempt01
```

The CSV scans `dv=16,64,128` and `N=1,2,4,8`. The JSON manifest records source
hashes and assumptions. The source-anchor check is a stale-assumption tripwire,
not semantic extraction of arbitrary Verilog: re-review manually after RTL edits.

## Mapping to the existing control

`../pv_accumulate.sv` uses 16 query lanes, one 512-bit V vector for each output
feature (16 keys), and 17 dependent vector operations per feature: SCALE followed
by key 0 through key 15. Phase 0 launches operands, phase 1/2 wait, phase 3
captures, phase 4 commits. The next dependent launch is five clocks after the
previous launch. Even fresh/zero-alpha cases execute SCALE in current control.

For always-valid weights/V and always-ready output, with no faults, counted from
the BEGIN handshake edge through the final output handshake edge **inclusive**:

- BEGIN: 1 cycle; WEIGHTS: 16 cycles.
- Each feature: VALUES handshake 1 + arithmetic 17×5 = 86 cycles.
- Final emission: PREFETCH + EMIT = 2 cycles per feature.
- Total: `17 + 88*dv`. Arithmetic residency is `85*dv`.

The N=1 schedule exactly reproduces this control count. This is a control-model
check, **not a claim that it was validated against a waveform**. HBM/V stalls,
weight stalls, normalization/output backpressure and upstream timing are excluded.
It counts a PV tile, not the entire attention request.

## Candidate, not implemented

For each group of N features, preload N V vectors in N cycles, then rotate among
eligible feature states with at most one vector-FMA launch per cycle. Each
feature preserves operation order and a minimum five-cycle dependence distance.
After the last launch, drain four cycles for capture/commit. No loading or output
overlap is assumed. The next group starts only after the previous drains.

This assumes simultaneous issue and older-result capture/commit are implementable,
with enough V/acc state access and tags. Existing phase control does not provide
that facility. The existing arithmetic register cuts suggest an independent-work
experiment, but its actual II, tagging, result timing and FTZ validation must be
verified in RTL before interpreting these numbers as achievable.

Each context payload counted here is V (64 bytes) + accumulator (64 bytes).
`extra_context_payload_bytes=(N-1)*128` is only a payload lower bound. It excludes
pending result storage, tags, ready/valid metadata, banking, duplicated ports,
muxes, masks and routing. Existing history/work banks remain 16KiB. **These byte
counts are not BRAM estimates or evidence of fixed area.**

A single ideal read of weights plus per-context V selection and acc read may
conflict with result writeback/history access. The follow-up RTL experiment must
explicitly implement these ports and count stalls; it may achieve less than this
schedule. No HBM bandwidth or end-to-end improvement can be inferred here.

## Counter names matter

`feedback_issue_gap` counts cycles with unfinished operations but no eligible
feature to launch. It excludes the final four-cycle drain per group. This is an
issue-schedule statistic, **not the existing MET1 feedback counter**. MET1 classifies
only phase 1/2 as feedback; phase 3 capture and phase 4 commit are progress. Thus
N=1 gives `feedback_issue_gap=64*dv`, versus MET1 feedback `34*dv`. Both definitions
are preserved in CSV to prevent silently re-labelling a larger number as measured
bubble. SCALE counts as a vector FMA operation but not as `perf_mac_issue`:
`vector_fma_issues=17*dv`, `pv_mac_issue_cycles=16*dv`.

No operand values are evaluated. Passing these tests establishes dependency order,
single-issue and cycle accounting within the model, not numerical equivalence.
The next gate is a separate RTL variant with random backpressure, tags, independent
arithmetic oracle, resource synthesis and final routed timing.


## Isolated C1 RTL experiment (not production integration)

```bash
bash prototypes/standard_attention/experiments/run_pv_interleaved.sh
```

The runner compiles current-source EasyFloat `PVArithmetic` (two internal FMA
register cuts), then builds three independent Verilator executables: unchanged
`pv_accumulate`, candidate CONTEXTS=1, and candidate CONTEXTS=4. No package manifest
or production module reference points to the candidate. Default environment is
the same as `../run_pv_accumulate.sh`; override FSA_TOOL_JAR/FSA_MAVEN_CACHE and
CHISEL_FIRTOOL_PATH when required. It creates a fresh `/tmp` output directory.

Candidate `pv_accumulate_interleaved.sv` preloads a group of V features, rotates
eligible states, and tags every launch. At launch+3 the result is captured; at
launch+4 it commits to that feature accumulator. A pending flag prevents that
feature reissuing before commit. SCALE and keys 0..15 preserve the original
per-feature sequence and identical FMA/FTZ. Query-lane masks remain independent.
Final feature results go to the inactive history bank. History bank ownership
still swaps only after the last output handshake. This standalone PV interface
has no last_tile flag: “final” here is the final **PV feature publication**, not
an entire attention-job or last-KV-tile test.

N=1 adds an explicit group-complete transition cycle, so it is numerically equal
but not cycle-identical to production or the simplified scheduling model. N=4
uses register arrays and integer scheduler indexes in this prototype; synthesis
mapping, port costs, dynamic muxes, timing closure and area are not accepted yet.
No claim of unchanged BRAM or a 4x accelerator improvement follows.

The test executes identical deterministic numerical fixtures for all variants,
checking each output word against the independent IEEE FP32 FMA + signed-result
FTZ recurrence before comparing cross-run digests. It covers dv16/64/128, fresh
and continuation, masks/newly-valid rows, order-sensitive cancellation, signed
FTZ, randomly withheld weights/V, and forced/random output stalls with payload
stability checks. It additionally rejects invalid dimensions, bad context,
NaN/Inf/subnormal inputs, wrong weight/value indexes and overflow, and resets
with buffered/in-flight work before restarting. This is not exhaustive fault
coverage and does not replace full SA01 or board startup regressions.

`check_pv_ab.py` requires matching successful tile/word counts and digest, plus
actual adjacent MAC-issue cycles in N=4. Suite cycle totals include reset/fault
work and different randomized backpressure trajectories as control timing changes;
**do not report their ratio as measured kernel/end-to-end speedup**. The next
acceptance gate needs controlled no-stall/stall-pattern per-tile timing, full-core
integration in an isolated branch, resources and routed frequency.

### Controlled per-tile timing mode

The runner also executes each built binary with `PV_CYCLE_MODE=1`. This is a
separate fresh process using exactly the same six numerical fixtures (fresh then
continuation for dv16/64/128), always-valid input sources and always-ready output.
`controlled-cycles.csv/json` count the BEGIN handshake edge through the last
output handshake edge **inclusive**. Reset, fault tests, setup outside BEGIN,
and post-completion checking are outside this interval. The digest now hashes
actual sampled output words before the accepting edge, after their independent
oracle comparison. All three actual-output digests must match.

The checker also verifies original cycles `17+88*dv` and candidate N1 cycles
`17+89*dv`; N1 has one extra group-complete transition per feature. N4 measurements
are reported directly, without asserting a theoretical prediction. Any cycle
comparison applies only to isolated PV with supplied operands and no downstream
backpressure. It does not establish the attention tile, board frequency, resource
cost or model-level performance. The randomized/fault-suite logs remain separate.

## Matched out-of-context synthesis resource check

```bash
bash prototypes/standard_attention/experiments/run_pv_ooc.sh /tmp/fsa-pv-interleaved.WEYKsO/rtl
```

Replace the generated RTL path with the actual validated run. The sequential
runner freezes the same `PVArithmetic.sv` for both variants, uses Vivado
2020.2_AR75986, `xcvu37p_CIV-fsvh2892-2L-e`, and reads a 6.667ns clock constraint
before identical out-of-context synthesis. It does not place or route.

Actual result `/tmp/fsa-pv-ooc.noipksux`:

| Resource | Original PV | N4 candidate | Difference |
|---|---:|---:|---:|
| LUT total | 24,660 | 28,536 | +3,876 (+15.72%) |
| Logic LUT | 20,252 | 21,158 | +906 |
| LUT as memory | 4,408 | 7,378 | +2,970 |
| FF | 8,934 | 7,957 | −977 (−10.94%) |
| DSP | 32 | 32 | 0 |
| BRAM tiles | 0 | 0 | 0 |

The baseline already uses distributed RAM for history/work, not BRAM. Candidate
history/work remains distributed RAM: it did **not** expand into a whole FF
bank in this synthesis. However, the port/access change is not free. The memory
inventory shows baseline bank1 has 512 RAM128X1D macros versus N4's 1024; bank0
also changes its memory mapping. N4 values/accumulators infer LUTRAM. This is
consistent with extra memory replication/port support and helps explain why LUT
memory grows even though FF falls. The memory inventory includes both macro and
child cells: do not sum all rows as independent physical resources.

These are standalone synthesis resources, not whole-board incremental counts.
Neither the reported positive synthesis slack nor the requested 6.667ns period
establishes routed 150MHz: placement, routing, clock/reset distribution, IO
constraints, neighboring blocks and integration remain untested. Do not combine
simulated cycle savings with assumed unchanged frequency to claim board speedup.

Frozen inputs, hash verification, utilization, memory inventory and synthesized
(non-routed) timing reports are archived in
[the OOC evidence directory](../../../docs/research/evidence/pv-feature-interleave-ooc-20261202).
