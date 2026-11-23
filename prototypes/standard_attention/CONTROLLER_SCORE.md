# Controller and synchronous scratchpad score path

Run from this checkout:

```bash
bash prototypes/standard_attention/run_controller_score.sh
```

Outputs go to a new `/tmp/fsa-controller-score.*` directory. Override
`FSA_TOOL_JAR`, `FSA_MAVEN_CACHE`, `CHISEL_FIRTOOL_PATH` and `FSA_CONST_PYTHON`
as described in [mesh/capture setup](MESH_CAPTURE.md). Current controller,
execution plans, SRAM, input alignment, mesh and EasyFloat sources are compiled
before the dependency JAR; class-origin checks reject stale JAR implementations.
Verilator runs with `--assert`; source hashes are rechecked at completion.

## What is connected

`GenerateControllerScore.scala` instantiates actual `MatrixEngineController`,
`BankedSRAM`, `InputDelayer`, the post-delayer data register, the 16x16 production
mesh with its optional FP32 tap, and real FP32 FMA adders. The scratchpad has 512
rows, two banks and four 64-bit subbanks per bank. Its generated synchronous
memory is simulated directly; C++ only supplies preload writes and commands.

The prototype adds function 31 only to its own elaboration's supported plans.
LOAD_STATIONARY uses the existing execution plan. The new dot-only plan reads K,
drives upward MAC/horizontal forwarding, and does not perform CMP, accumulator,
exp, or normalization operations. Production defaults and the published ISA are
unchanged. The prototype command port is not an extension of the deployed
frontend or Python instruction encoder.

Q rows are preloaded in reverse query order. Load uses reverse/delay flags false;
K uses `(revInput, delayOutput, revOutput)=(true,true,true)`. Commands use stride 1.
For the test's pre-rising-edge convention, a command accepted at C produces its
first SRAM request at C+2, SRAM data at C+3 and first PE input at C+4. K row r is
further delayed by `2*(15-r)`. Relative to first K SRAM request B, raw score
lane c/key beat j arrives at `B+34+c+j`; all aligned lanes arrive at `B+49+j`.
These are harness timings, not a prediction of host/DMA command latency.

## Reservation and completion

The SV wrapper reserves a whole 16-beat score wave before allowing a dot command.
A reservation handshake supplies one credit; the dot command consumes it.
`wave_pending` blocks another command until all aligned beats have been captured.
The tile descriptor's slice count is latched on begin. Subsequent slices use
FP32 score banks and real FMA(old,1,partial); the PE pipeline is unchanged.

The controller's fixed timer may finish before capture/addition. Wrapper `busy`
therefore remains asserted until the final score beat is consumed. After the last
slice is issued, new commands, begins and preload writes are blocked while final
arithmetic or output is pending. `ctrl_busy` is observable separately from task
`busy`. Partial aligned validity raises a sticky diagnostic, which requires abort
and reset; it is not an automatic recovery protocol.

## Scope

This is a connected score-path test, not full accelerator or attention support.
Host preload uses full-row writes rather than the production DMA narrow-write
port. The wrapper serializes commands; it does not validate production command
overlap, non-unit/negative stride, instruction decoding, semaphore dependency
acquisition/release, or DMA traffic. Header releaseValid is false.

Startup reset followed by explicit 96-cycle flush is tested. Reset with work in
flight is not tested in this controller harness; the earlier mesh-only reset
checks cannot be inherited. `flush` is a startup drain control, not a runtime
pause. Mask, scale, softmax, PV, normalization, model execution, routed timing and
bitstream generation remain separate work. Simulated fixture cycle totals are
not an attention performance result.

## Independent accepted run

The final frozen source run `/tmp/fsa-controller-score.OwiNUU` exited 0 with
source hash verification passed. Seven complete tiles (two d16, three d64,
two d128) passed all checks:

| Check | Count |
|---|---:|
| Accepted load/dot instructions | 60 |
| Preload writes / synchronous read requests | 960 / 960 |
| SRAM data / PE control-and-data checks | 15,360 / 15,360 |
| Raw / aligned FP32 partial scores | 7,680 / 7,680 |
| Real inter-slice FP32 additions | 5,888 |
| Final score words | 1,792 |
| Controller-idle cycles blocked on final responses | 400 |
| Dot rejection without capture reservation, controller idle | 7 |

The suite checks repeated tiles, precision retention, ordered FP32 rounding,
random lane stalls and stable output under backpressure. All expected timing is
computed from command acceptance rather than inferred from observed outputs.
The full run spans 5,511 fixture cycles including preload and injected stalls;
it does not measure production throughput.

[Archived evidence](../../docs/standard-attention/evidence/controller-score-checkpoint/manifest.json)
contains logs, current-source origins, source/compiler/tool hashes and generated
RTL hashes. Production default sources are unchanged in this checkpoint.
