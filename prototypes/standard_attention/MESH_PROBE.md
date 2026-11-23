# Production mesh raw-score observation test

```bash
bash prototypes/standard_attention/run_mesh_probe.sh
```

This standalone runner recompiles the current EasyFloat, FSA arithmetic, PE, CMP
and SystolicArray Scala sources. Source classes precede the bootstrap tool JAR;
the generator checks their code origins. See REAL_ADDER.md for bootstrap JAR and
compiler provenance. The additional Scala `-Ymacro-annotations` option is required
for Chisel's production `@instantiable` PE hierarchy. Result folders are isolated
`/tmp/fsa-mesh-probe.*` directories, containing version/hash/generation/build/test
logs. No FPGA, prior build or dependency environment is modified.

`FSA_CONST_PYTHON` defaults to the existing numerical-test interpreter at
`/home/zhangsi/tmp/FSA-m1/a150-llm-backend/generators/fsa/python/.venv/bin/python`;
set this variable to another already-installed Python with NumPy if necessary.
The runner records its versions and hashes the current fp_consts.py and pyeasyfloat
sources. An isolated, strict `uv` shim accepts only PyFPConst's exact invocation
of the current fp_consts.py and executes it with that interpreter. This avoids
network/package resolution and does not substitute constants. It is a standalone
verification convenience, NOT the production build entry point. Tool overrides
FSA_TOOL_JAR, FSA_MAVEN_CACHE and CHISEL_FIRTOOL_PATH remain available.

## Contracts checked

The actual 4x4 and 16x16 meshes use PE internal latency one, horizontal link one
and vertical total hop two. CMP commands are invalid. The optional score tap
observes the same FP32 registered top output that feeds CMP, before its element
precision conversion. A default-off elaboration smoke check confirms the default
array has no score_probe port.

The driver first resets and drains invalid tokens for 6*N cycles: production
horizontal links intentionally have no reset, and a zero initialized Verilator
state must not be mistaken for a valid reset guarantee. It loads Q in reverse
query order through the resident shift chain, then drives K from bottom row
upward with two-cycle row offsets. Sampling immediately before each rising edge:

* `raw[c]` score for key `j` appears at `T + 2*N + j + c`.
* Delaying each lane by `N-1-c` aligns all lanes at `T + 3*N - 1 + j`.
* Lane is query index; beat is key index. Each lane/beat is checked numerically
  against a bottom-to-top FP32 fused-MAC reference.
* Valid is checked on every observed cycle, including absence of extra tokens.

Six different Q/K slices execute as two groups of three without reset inside each
group. Between groups the previously used mesh is reset and flushed. Loading a
new resident tile waits until the preceding score wavefront has drained; this is
not a claim of zero-gap launch throughput. Each group includes the FP16 input
`1+2^-10`, whose square must be FP32 `0x3f804008`, distinguishable from a result
rounded back through FP16. Integers and that exact fractional product restrict the
numerical oracle to a well-defined finite range; no NaN/Inf/FTZ claim is made.

Observed executable results:

* 4x4: 192 raw/aligned score comparisons, six precision checks, 296 cycles.
* 16x16: 3072 raw/aligned score comparisons, six precision checks, 944 cycles.

This validates real PE arithmetic and raw-score lane/time mapping. It bypasses the
production controller, InputDelayer, scratchpad, ISA and DMA. The aligned output
is not yet connected to score_capture or masked softmax. No standard model, full
legacy regression, synthesis/placement/timing, resource or board result follows
from these checks. The default-off interface smoke is not bitstream equivalence.
