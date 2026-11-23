# Real mesh score accumulation prototype

Run from the repository root:

```bash
bash prototypes/standard_attention/run_mesh_capture.sh
```

The runner creates a fresh `/tmp/fsa-mesh-capture.*` directory containing tool
versions, source/compiler hashes, generated RTL, build logs and test output.
Tool/cache overrides match `run_mesh_probe.sh`: `FSA_TOOL_JAR`,
`FSA_MAVEN_CACHE`, `CHISEL_FIRTOOL_PATH`, and `FSA_CONST_PYTHON`. The dependency
JAR bootstraps compilation only. Current EasyFloat, FSA arithmetic, PE, CMP,
SystolicArray and both new harness classes are compiled first; elaboration rejects
JAR origins for the production arithmetic/mesh classes. The isolated uv shim
runs the current `fp_consts.py` using the specified installed Python environment.

`GenerateMeshCaptureParts.scala` elaborates the actual 16×16 production mesh and
16 FP32 EasyFloat FMA adders **together**, so FIRRTL assigns distinct module names
to the mesh FP16×FP16+FP32 arithmetic and the FP32×FP32+FP32 adders. This avoids
concatenating independently generated modules with the same `FMA` name.

`mesh_score_capture.sv` connects the aligned mesh outputs directly to
`score_capture`, then feeds each bank's actual arithmetic request through
FMA(old, 1, partial) and an elastic result register. The test supplies Q/K operands
and PE commands, never arithmetic results. No FP16 conversion occurs between
the pre-CMP score tap and FP32 inter-slice accumulation.

Lane c corresponds to query c; output beat j corresponds to key j. Each tile is
16×16 scores. Four/eight waves of 16 feature dimensions produce d64/d128 scores.
Each 16-feature partial follows bottom-to-top PE FMA order; slice 0 initializes
storage and remaining slices add in increasing order. This staged FP32 rounding
contract need not equal a different full-dot reduction tree bit-for-bit.

The issuer must reserve all 16 beats before launching a wave. A partial aligned
valid vector raises a sticky protocol error rather than being silently discarded.
Reset clears new capture/adder state, but the original mesh links are unreset:
hold `flush=1` and send 96 cycles of invalid PE inputs after reset, then deassert
flush before any transaction. `flush` is a test-harness drain control, **not** a
runtime pause/abort mechanism: it does not clear banks and would discard valid
results if asserted mid-transaction. Production integration needs explicit
upstream stop/drain and completion management.

This is a standalone sliced QK dot-product integration. It bypasses production
ISA, MatrixEngineController, scratchpad and InputDelayer. It does not implement
attention scale, masks, softmax, PV, normalization, model inference or an FPGA
bitstream. A passing test does not establish 150 MHz timing or board performance.

## Accepted checkpoint

The integrator independently reran the frozen runner from sources; it exited 0
in `/tmp/fsa-mesh-capture.jM3Aq8`. End-of-run source hash verification passed.
Seven complete tiles (four d64, two d128, one d16) checked 8,448 partial words at
each raw/aligned boundary, 6,656 real FP32 additions and 1,792 final score words.
Including the three reset/abort fixtures, the log reports 9,171 raw checks,
9,072 aligned checks and 6,663 accepted additions. All comparisons passed.

Discriminating fixtures retain `0x3b001000` after partial-score cancellation and
check ordered `2^24 + 1 - 2^24 = 0` rounding. Per-tile token/add counts, A/B/A reuse,
independent lane stalls, final-response delay and stable stalled outputs are
checked. Reset fixtures interrupt mesh flight, partial capture and an actually
accepted FP32 addition while its response is blocked. The run includes 200 output
stall cycles and takes 6,344 simulated cycles including fixtures; this is not an
accelerator throughput benchmark.

The bounded finite-normal/zero input domain uses an independent host binary32
scoreboard with explicit FMA order and fast-math disabled. It is not a general
special-value EasyFloat proof. Q-load and stalled-output reset, malformed partial
valid injection, NaN/Inf/subnormal/overflow coverage remain untested in this
connected harness. The separate capture tests provide additional protocol checks,
but their coverage must not be attributed to this complete mesh path.

Selected logs, tool versions and hashes are retained in
[acceptance evidence](../../docs/standard-attention/evidence/mesh-capture-checkpoint/manifest.json).
