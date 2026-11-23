# Real MMIO attention simulation

This isolated RTL test drives the actual `mmio_shared_attention` core through
AXI-Lite descriptor writes, START, STATUS, completed ID and ACK. It does not
program a board or execute a pretrained model.

Use the cached Scala/Chisel/firtool/Verilator environment documented in
[MMIO_CONTROL.md](MMIO_CONTROL.md) and the existing full-core runners. The runner
requires `FSA_TOOL_JAR`, `FSA_MAVEN_CACHE`, `CHISEL_FIRTOOL_PATH` and
`FSA_CONST_PYTHON` when their local defaults do not apply. It does not download
dependencies. The bootstrap JAR supplies dependencies; current source classes are
compiled ahead of it and their origins checked during generation.

```bash
bash prototypes/standard_attention/run_mmio_attention.sh
# Set RUN to the fresh Results directory printed by the runner.
RUN=/tmp/fsa-mmio-attention.REPLACE
"$FSA_CONST_PYTHON" examples/standard_attention/verify_mmio_attention.py "$RUN"
```

The Python interpreter must have Torch installed. This second check loads the
first successful task's exact quantized Q/K/V captures and evaluates independent
FP64 true-exp attention; it does not reuse the C++ expected output or PWL tables.
Its scope is only that captured 16-query/16-key d16 tile. Other cases use the
independent C++ sliced-FP32, PWL64, PV and reciprocal reference.

The runtime covers dimensions 16/64/128, causal and noncausal padding, unequal
head/value dimensions, empty KV/query, three successive KV tiles, bus stalls,
invalid core descriptor and final write-response failure. A final B error must
not report success even when all output bytes have reached memory. Successful
output counts exclude this failed job. Reset recovery includes 96 flush cycles.

See [contract](../../docs/standard-attention/mmio-runtime-contract.md),
[acceptance](../../docs/standard-attention/mmio-runtime-review.md) and
[board integration plan](../../docs/standard-attention/board-embedding-plan.md).
There is no production BAR assignment, real XDMA transport or new bitstream here.
