# Standard-attention NM37 physical bring-up

The new SA01 design needs a new whole-board build. The existing A150/IFETCH
bitstream implements a different interface and is not usable for this backend.

```bash
export FSA_VIVADO=/opt/Xilinx_2020.2/Vivado/2020.2/bin/vivado
bash prototypes/standard_attention/run_nm37_implementation.sh "$ELAB_RESULT"
```

Use an accepted elaboration result from [the integration instructions](../../prototypes/standard_attention/NM37_INTEGRATION.md). The runner first
rechecks original elaboration source hashes and structural checks. It creates a
new `/tmp/fsa-nm37-standard-implementation.*` directory, copies generated RTL,
constraints, IP scripts and the board shell, and records SHA256 hashes. Sources
come from both firtool file lists, deduplicated and required to be local files.
Fresh IP is generated for `xcvu37p_CIV-fsvh2892-2L-e` at DUT150/APB100. No old
checkpoint is read. The script runs synth/opt/place/route and emits timing,
utilization, clocks, CDC, check_timing and exceptions. It does not export a bit
or program any device.

This first physical candidate uses the shell's placement/routing directives
without applying the old core's separately audited reset-replication pass.
That pass's assumptions must be checked against the new netlist before reuse.
Failure to meet 150MHz is an experiment result, not permission to relabel the
image or relax clock constraints. Reports and failed attempts remain intact.

The runner's final guard checks expected clock periods and nonnegative global
setup/hold slack. This is **not release acceptance**: pulse-width/min-period,
unconstrained endpoints, exceptions, CDC/reset structure, DRC and complete
resource reports still need inspection. A successful process alone is not an
approved image. No release marker or bitstream is produced by this runner.

## First launched candidate

- RTL elaboration: `/tmp/fsa-nm37-attention-elaboration.XPGN3c`.
- Output: `/tmp/fsa-nm37-standard-implementation.9gSApf`.
- Source parent: `d9e2c6a4`; first runner/Tcl snapshot under the output directory.
- Tool observed: Vivado `2020.2_AR75986`.
- Status at checkpoint: live IP generation, no synthesis/timing result yet.
- Inspect `implementation.log`, then `exit-code.txt` when terminal; never infer
  process completion from a temporarily quiet log. `inputs.json` binds frozen
  input files and the runner rechecks them after Vivado exits.

Hardware testing remains blocked until a new image passes physical acceptance
and is explicitly programmed by the operator. Software/model work can continue
independently. No pretrained model or hardware result is claimed here.

## Independent summary check

After the current routed report exists, run:

```bash
python3 prototypes/standard_attention/check_physical_timing.py "$IMPL_RESULT/design/obj/audit/timing.txt"
```

This checks all twelve global summary fields: setup, hold and pulse-width worst
slack, total negative slack and failing/total endpoints. Missing, nonfinite or
malformed metrics are rejected, and empty endpoint sets do not pass. It reports
`full_physical_acceptance=false` even when the summary passes: route completion,
DRC, expected clocks, exceptions, unconstrained endpoints and CDC/reset still
need review. The running frozen Vivado candidate is not modified by this helper.

Four parser tests (including independent pulse-width failure) and a historical
A120 routed report pass their expected checks; archived under
`evidence/physical-timing-check/`. This is no evidence for current SA01 timing.

## Retain route and DRC evidence for already-running builds

New implementation runs emit `audit/route_status.txt` and `audit/drc.txt` before
the final timing guard. Already-running builds use frozen Tcl, which is not
modified. Once their `post_route.dcp` exists **and the implementation process is
terminal**, collect the missing evidence into a new directory:

```bash
AUDIT_ROOT=$(mktemp -d /tmp/fsa-standard-route-review.XXXXXX)
sha256sum "$IMPL_RESULT/design/obj/post_route.dcp" > "$AUDIT_ROOT/dcp-before.sha256"
"$FSA_VIVADO" -mode batch -source prototypes/standard_attention/report_routed_checkpoint.tcl \
  -log "$AUDIT_ROOT/vivado.log" -journal "$AUDIT_ROOT/vivado.jou" -tclargs \
  "$IMPL_RESULT/design/obj/post_route.dcp" "$AUDIT_ROOT/reports"
sha256sum -c "$AUDIT_ROOT/dcp-before.sha256"
python3 prototypes/standard_attention/check_physical_timing.py "$AUDIT_ROOT/reports/timing.txt"
```

This entry only opens the existing checkpoint and creates reports. It refuses an
existing output directory and never adjusts constraints, reruns optimization or
writes a checkpoint/bitstream. Missing expected clocks are an error, not a pass;
retain reports and diagnose the original constraint loading. Report generation
success does not waive DRC, unrouted nets, exceptions, CDC or timing violations.
The helper has been executed against the completed all-arithmetic `NRHb7C`
checkpoint. Reports are retained in `evidence/all-arithmetic-routed-audit`:
route completion passes, but setup fails, and CDC/constraint findings remain
open. This is a diagnosed failed candidate, not physical acceptance of newer
packages. See [the targeted reset-chain review](reset-chain-review.md) for the
implemented three-flop chain with missing ASYNC_REG. Its guarded annotation passes the separate checkpoint experiment and is now
applied after synthesis for new launches. Previously frozen physical runs remain
unchanged; the annotation alone does not close physical acceptance.

## HBM inactive-port and external-reset diagnosis (running)

The NRHb7C routed check_timing report lists 30 constant-clock READY endpoints
on HBM interfaces 1–15, and prst_n as the single port without input delay.
Source AXIHBM.scala exposes only AXI_00; generated design.shell.sdc contains
`set_false_path -through [get_ports {prst_n}]`. Neither source fact alone
waives the implemented findings: check_timing still lists zero input ports
with a recognized false-path exemption.

`inspect_hbm_constraints.tcl DCP NEW_OUTPUT_DIR` is a read-only diagnostic
which enumerates READY/clock/reset drivers for HBM ports 0–15, checks the exact
30 inactive READY endpoints, and records prst_n endpoint fanout plus original
exceptions/check_timing. First validation is running at
`/tmp/fsa-hbm-constraints-review01` against the preserved NRHb7C routed DCP.
No pass, constant tie-off conclusion, timing waiver or new image acceptance
is claimed until the actual driver evidence is inspected. It does not modify
constraints or write checkpoints.

The first HBM inspection was explicitly terminated (exit 143) after its
`get_nets -segments` traversal expanded shared constant nets into hundreds of
thousands of repeated aliases. Its partial output is retained, not accepted.
The diagnostic now queries leaf output drivers of each endpoint's net and
avoids enumerating all constant-net segments. Validation attempt02 is running
at `/tmp/fsa-hbm-constraints-review02`; implementation/model jobs were not
stopped or changed. No endpoint waiver follows from the partial first run.

Attempt02 completes with exit 0 and unchanged checkpoint hash. See
[HBM and external reset review](hbm-constraint-review.md) for individual
endpoint findings and their checkpoint-specific limits.
