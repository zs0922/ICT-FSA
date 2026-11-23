# Internal arithmetic path diagnosis (not timing acceptance)

`report_arithmetic_paths.tcl` opens an existing checkpoint without modifying it
and reports paths between FDRE/FDSE registers within each arithmetic block.
It excludes cross-block paths and endpoints in other primitive types; it is not
a complete constraint, CDC, or timing audit. Use a new output directory.

The first completed diagnostic opened the softmax-only implementation's
`/tmp/fsa-nm37-standard-implementation.aQCRHA/design/obj/post_synth.dcp`.
Reports are preserved in `evidence/arithmetic-path-diagnostic`. That invocation
completed, but its paths have no clock group and `Slack: inf`. Therefore **none
of these slack values demonstrate timing closure**. The original in-process
synthesis report has finite slack; checkpoint clock/IP restoration must be
resolved before comparing slack from standalone checkpoint analysis. The helper
now also records clocks and explicitly warns about this limitation.

| Block | Reported longest internal data delay | Logic levels | Endpoint observation |
|---|---:|---:|---|
| online softmax | 11.270 ns | 51 | base2 register through EXP2 to exp-value register |
| PV (before internal pipeline) | 14.500 ns | 68 | feature select through FMA to shadow reset |
| normalization | 10.740 ns | 50 | denominator through arithmetic to state enable |
| score finalize | 9.396 ns | 41 | scale through arithmetic/comparison to maxima enable |

Delays include estimated unplaced routing. They locate candidate logic chains,
but must not be inverted to claim a board maximum frequency. The PV row belongs
to the old combinational PV implementation, not the current pipelined candidate.

Next work: retain running whole-board implementations; inspect their correctly
constrained reports, then isolate residual operators before selecting additional
pipeline cuts. For normalization, the reciprocal already exposes `fmaLatency`
so an internally pipelined FMA is possible, but its scheduling and reset tests
must be rerun. EXP2 also contains a FMA and requires matching delays for exponent,
sign and exception paths if pipelined. No arithmetic or controller change is
accepted solely on this diagnostic.

A separate follow-up at `/tmp/fsa-arithmetic-paths-softmax03` explicitly reloads
the frozen build's original `design.shell.sdc` after opening the same checkpoint.
The helper accepts this optional third argument and records `clocks.txt`. This
run is pending: restoring shell clocks must be verified, not assumed to restore
all vendor IP constraints. Original unclocked diagnostic reports remain intact.
