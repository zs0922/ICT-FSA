# Descriptor-driven autonomous attention prototype

This checkpoint connects the Q/K AXI reader to real BankedSRAM and owns
LOAD/reserve/DOT issue. The testbench submits descriptors and memory responses;
it no longer writes SRAM or injects compute commands. The existing PE depth,
legacy ISA, production board RTL and old build artifacts are unchanged.

One descriptor covers one 16-key tile for up to 16 query lanes. Software still
submits successive tiles and query blocks; this is not a full-model scheduler.
Head and value dimensions independently support 16, 64 and 128. Scale, causal
position masking, padding, online accumulation and final output semantics follow
the previous attention checkpoint. Read [descriptor/ownership contract](../../docs/standard-attention/autonomous-contract.md)
before constructing descriptors. Host aperture and Q identity are assertions by
a trusted caller, not allocation or content authentication.

## Reproduce

From the repository root, using the existing isolated-prototype environment:

```bash
export FSA_TOOL_JAR=/path/to/generator.jar
export FSA_MAVEN_CACHE="$HOME/.cache/coursier/v1/https/repo1.maven.org/maven2"
export CHISEL_FIRTOOL_PATH=/path/to/circt/bin
export FSA_CONST_PYTHON=/path/to/python-with-numpy
bash prototypes/standard_attention/run_autonomous_attention.sh
"$FSA_CONST_PYTHON" examples/standard_attention/test_descriptor.py
# Requires torch in this Python environment; use the result directory printed above.
"$FSA_CONST_PYTHON" examples/standard_attention/verify_attention_readback.py /tmp/fsa-autonomous-attention.XXXXXX
```

The runner creates a new directory, compiles current Scala sources ahead of the
bootstrap JAR, checks class origins, elaborates RTL, builds an assertion-enabled
Verilator executable, and verifies source hashes after execution. It never
programs a board or downloads dependencies. Existing Scala 2.13.16/Chisel 6.7.0
artifacts and firtool 1.75.0 are required. Exact accepted tool versions and JAR
hash are archived in checkpoint evidence. These development runners are not a
replacement for the production `scripts/fsa.py` board flow.

## Coverage and interpretation

The independent oracle checks SRAM read timing, PE control/data wavefronts,
scaled scores, masks, online weights, numerators and reconstructed output memory.
Randomized backpressure exercises Q/K and V reads, arithmetic and AW/W/B writes,
including W-before-AW and completion waiting for final B. Tests include causal
and noncausal cases, empty/padded queries/KV, unequal Q/KV lengths, 64 successive
KV tiles, descriptor input mutation, address bounds/overlap, continuation identity,
Q/K RRESP failure, first/middle/last B failure and quiescent reset.

The 64-tile case is one query block attending to up to 1024 keys, not a complete
1024-query model inference. This top does not rerun V RRESP or malformed RLAST
cases; those remain covered by the reader and earlier integration checkpoints.
Python readback independently checks the first completed 256-word output against
the arithmetic oracle. It does not independently re-run every RTL fixture.

Successful output and failed-task partial writes are counted separately. Test
cycles include stalls, injected errors and resets and are not hardware performance.
See [acceptance](../../docs/standard-attention/autonomous-review.md).

## Next integration gate

Q/K read, V read and output write are separate simulated AXI ports. Shared AXI
arbitration/response ownership, production MMIO/capability/completion registers,
host allocation lifetime, full accelerator regression, synthesis/place-and-route
and real-model validation remain pending. There is no new bitstream from this
checkpoint and no change to historical board measurements.
