# Standalone FP32 PV and normalization prototypes

These are separately simulated RTL modules, not yet connected to the controller
or production attention engine. No PE pipeline or existing bitstream changes.

## Reproduce

From the repository root, with the same Scala/Chisel/firtool/Verilator environment
as the controller prototype:

```bash
bash prototypes/standard_attention/run_pv_accumulate.sh
bash prototypes/standard_attention/run_normalize.sh
FSA_NORMALIZE_SEED=false bash prototypes/standard_attention/run_normalize.sh
FSA_NORMALIZE_SEED=default bash prototypes/standard_attention/run_normalize.sh
```

Each runner creates a fresh `/tmp` directory, compiles current EasyFloat sources
before the bootstrap JAR, checks class origin, enables RTL assertions, and checks
source hashes after simulation. Override `FSA_TOOL_JAR`, `FSA_MAVEN_CACHE` and
`CHISEL_FIRTOOL_PATH` when using another machine; defaults reflect this development
machine. These are prototype runners, not the production board build entry point.
The legacy-seed runs PASS only when they reproduce the expected numerical defect;
their PASS is not an accuracy acceptance.

## PV interface and arithmetic

`pv_accumulate.sv` accepts one descriptor (fresh, value_dim, 16 alpha values and
cumulative row-valid bits), then 16 key-major weight beats, each containing 16
query weights/keep bits. It next accepts one V beat per value feature; each beat
contains that feature for 16 keys. The caller must supply this transposed layout.
Output is feature-major, with 16 query numerator values per beat.

Dimensions 16/64/128 refer to the V/output feature dimension. For each feature
and query, one real FP32 EasyFloat FMA first computes `round(alpha * old_num)`;
16 ordered FMAs then add `weight[key] * V[key]`. Scaling happens once per key tile
per numerator element, not once per value slice. Fresh contexts and alpha zero
bypass old storage. The module buffers weights and calculates the entire tile
in shadow storage before exposing outputs. History commits only on the last
output handshake. There is one job in flight and no V/compute overlap.

The prototype uses 16 internally pipelined FP32 FMAs, reusing them for the scale and
16 accumulation steps per feature. History and shadow each contain 128 x 512
bits; these are RTL storage sizes, not measured FPGA RAM utilization.

Inputs must be finite normal values or signed zero; alpha/weights must be in
[0,1], even on masked lanes. Values may be negative. Masked weights are ignored
arithmetically. Continuations must preserve the value dimension and cannot lose
previously valid rows; newly valid rows require alpha zero. Invalid indices,
unsupported input numbers and arithmetic overflow cause a sticky fault. PV FMA
results explicitly use signed flush-to-zero (FTZ) for underflow, including history
scaling and each key accumulation; this permits tiny real-model softmax weights.
Exact cancellation remains legal. The wrapper exposes underflow for diagnostics;
it no longer makes an otherwise valid zero result an error. This result FTZ policy
is separate from input subnormal rejection and from normalization guards. Reset clears the
history-valid state rather than physically clearing all storage.

## Final normalization interface and arithmetic

`normalize.sv` latches dimension, 16 denominators and row-valid bits. It prepares
reciprocals serially, then consumes feature-major numerator vectors and emits
16 normalized query values per feature, with elastic output backpressure.
Descriptor changes while busy have no effect. Last output acceptance pulses done.

Valid rows require a finite normal denominator >= 1; empty rows require zero
and emit zero. All numerator lanes are checked for finite normal/zero input.
Reciprocal or product underflow is rejected instead of silently flushing. Errors
are sticky until reset. Unlike PV, this is a streaming stage: a late error may
follow earlier outputs, so consumers must discard the entire failed transaction.

The arithmetic is real EasyFloat Reciprocal plus RawFloat_FMA/Rounding and 16
FP32 multiplication FMAs. It is an approximate reciprocal/multiply, not an
IEEE correctly rounded divider. The prototype explicitly selects the new
`useThreeQuarterSeed=true` parameter. Default callers still select false and
retain the previous initial value, iteration count and latency.

## Integration obligations

The controller/online-softmax wrapper, PV and normalization are currently
separate tests. To connect them, retain matching max/denominator/numerator context,
block the next key tile until PV completion, and coordinate commit/reset/faults.
Online state currently commits at final weight acceptance; PV commits later.
A PV error must invalidate both histories rather than continue with mixed tiles.
Normalize only after the final key tile, and expose results to software only after
successful whole-job completion. Query/head identity and V memory fetch/layout
remain integration responsibilities. No model accuracy, board frequency or
performance result can be inferred from these standalone simulation cycles.
