# PV feature interleaving: executable scheduling model

This directory is experimental analysis only. No RTL, board image, PnR input,
FP32 implementation or existing test result is modified. The model predicts a
schedule under explicit port assumptions; it does not measure speedup.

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
