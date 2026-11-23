# Memory-fed attention with acknowledged output writeback

This opt-in simulation connects the existing real controller/SRAM/PE attention
chain, AXI V reader and AXI output writer. It does not modify production FSA
MMIO, ISA, NM37 wiring, PE depth or any existing image.

```bash
bash prototypes/standard_attention/run_writeback_controller_attention.sh
# Replace this path with the fresh result directory printed by the runner:
python examples/standard_attention/verify_attention_readback.py /tmp/fsa-writeback-controller-attention.XXXXXX
```

The runner creates a new temporary directory, compiles current arithmetic and
controller sources ahead of the bootstrap dependency JAR, elaborates with PWL64
EXP2 and the prototype reciprocal seed, and runs Verilator with assertions.
The first successful task exports `attention-output.bin` from the write-memory
scoreboard and `attention-expected.bin` from the independent arithmetic oracle.
The Python check decodes those bytes to `[query, feature]` and applies the same
5e-7 mixed arithmetic tolerance; its result is not a real-model validation.
Source and tool hashes are retained and rechecked after execution. Use the
existing documented toolchain/cache; no board or model weights are accessed.

## Task boundary

The descriptor still covers a single KV tile of one query block. Nonfinal tiles
update online state without producing memory writes. On the final tile, the
normalizer produces `[feature][16 query lanes]` FP32 vectors. The writer buffers
all features, then writes them to the latched output address using AXI256 bursts.
The final tile's completion must wait for both computation and successful final
write acknowledgement. Intermediate tile completion is not a publishable result.

The output destination needs `value_dim * 64` bytes even for a partial query
block. All invalid rows retain their zero slots. Layout and failure ownership
are specified in [the output contract](../../docs/standard-attention/output-writeback-contract.md).
A final B failure invalidates the entire output, including earlier acknowledged
bursts. Neither a received output vector nor an issued WLAST makes the task done.

There is no cancellation of asserted AW/W/AR transactions. Errors block further
compute admission and publication; already-started memory traffic must drain
before local reset. A producer fault before its complete tile reaches the writer
can leave local collection pending. Missing memory responses can require a
coordinated fabric reset. This harness does not provide a timeout recovery policy.

## Limits

Q/K still enter through testbench-controlled scratchpad preload and commands.
V reads and output writes use behavioral AXI slaves, not the board crossbar or
HBM. The 64-bit test address space does not enforce device allocations or physical
HBM capacity. Production must add bounded descriptors, ownership, Q/K loading,
AXI ID routing and host completion registers, then complete full accelerator and
physical validation. Testbench cycle counts are not board throughput measurements.
