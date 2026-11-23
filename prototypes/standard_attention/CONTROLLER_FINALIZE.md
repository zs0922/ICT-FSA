# Controller-to-final-score prototype

Run from repository root:

```bash
bash prototypes/standard_attention/run_controller_finalize.sh
```

The runner compiles current Scala sources, elaborates real controller/SRAM/PE and
FP32 arithmetic in one namespace, builds with Verilator assertions enabled, and
checks source hashes after simulation. Each run creates a fresh
`/tmp/fsa-controller-finalize.*` directory. It shares the bootstrap tool paths and
overrides (`FSA_TOOL_JAR`, `FSA_MAVEN_CACHE`, `CHISEL_FIRTOOL_PATH`,
`FSA_CONST_PYTHON`) documented by the earlier controller runner. The JAR supplies
tool dependencies, not the current datapath classes; class origins are checked.

## Interfaces and sequence

`controller_score_finalize` retains the controller prototype's full-row SRAM
preload, command, reserve, raw/aligned score probes and add-stall test controls.
It replaces externally supplied slice count with `head_dim` (16, 64 or 128), and
adds `causal`, `query_base`, `key_base`, `query_end`, `kv_length`. See
[SCORE_FINALIZE_CONTRACT.md](SCORE_FINALIZE_CONTRACT.md) for the exact absolute
position, scale and finite-normal numerical domain.

1. Reset and drain with 96 invalid/flush cycles. Flush is not a runtime pause.
2. Preload Q and K full rows while idle, using the controller test's layout.
3. Handshake one descriptor. The same event starts capture and finalization;
   head dimension selects 1/4/8 physical dimension slices.
4. For each slice, load stationary Q, acquire full-tile capture credit and issue
   the prototype dot command. Real controller, SRAM read and PE wavefronts execute.
5. Consume 16 output key beats, each carrying 16 query scores and keep bits.
   `max_bits` and `max_valid` represent the completed **tile** maxima.
6. `busy` remains high through final output acceptance; `tile_done` pulses after
   the last handshake. New begin and SRAM writes are blocked while occupied.

Malformed descriptors are consumed and report sticky `protocol_error`; all
public work admission and output then close until reset+drain. Unsupported head
dimensions use a safe internal slice placeholder solely to reach explicit error
reporting, never to run a dimension with different semantics.

`GenerateControllerFinalize.scala` emits a stable `ScoreScaleFMA` wrapper beside
`ControllerScoreParts`. Compile `score_finalize.sv` with
`-DFSA_INTEGRATED_FINALIZE` for this wrapper. Without the macro, the standalone
finalizer test continues to use its own generated FMA top. Do not concatenate
independently generated FP16/FP32 arithmetic netlists with colliding module names.

## What this proves and does not prove

The test checks actual synchronous SRAM data, delayed PE control/data, raw and
aligned scores, ordered FP32 slice sums, scale-once behavior, causal/padding masks,
and tile maxima. Descriptors are poisoned after begin; consumer stalls exercise
output stability and task ownership. Tests include repeated dimensions, negative
maxima, decode positions, fully masked rows and invalid descriptors.

The fixture's cycles are simulation sequencing, not attention performance.
No online softmax, exponentiation, denominator, PV or model inference runs here.
Production DMA/frontend/semaphore integration and runtime reset during computation
remain untested. Integrated PE-driven numeric fault injection is also pending;
the standalone finalizer has separate numeric-domain rejection tests. Existing PE
pipeline depth, production ISA and bitstreams are unchanged.

See [review and evidence](../../docs/standard-attention/controller-finalize-review.md).
