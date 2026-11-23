# Real attention through generated NM37 memory components

This checkpoint connects the packaged real `axi_control_attention` core to the actual generated `AXI4Xbar`, `AXI4UserYanker` and `HBMAXIStartupGate` modules. The test bench supplies a behavioral memory slave and keeps the XDMA-side crossbar input idle. It tests computation through the memory chain, not simultaneous real attention and XDMA contention.

## Wiring and verification boundary

The generated crossbar uses attention input 1. Two-bit local attention IDs map to merged IDs 16–19. The test wrapper asserts that every outbound memory address transaction has that prefix; the external fixture sees the low two bits and response IDs are extended with the same prefix. This preserves the existing numerical memory oracle without silently discarding an unexpected outbound owner. Addresses are narrowed to the actual 34-bit memory path and explicitly zero-extended at the fixture boundary; descriptors remain subject to the core's fixed 256MiB physical guard.

The actual UserYanker saves response echo metadata by transaction ID and restores it on completion. The actual startup gate is included, but its enable is driven by the core's initialization signal **in this fixture only**. The real APB/PHY startup controller, CDC and its enable sequence are not instantiated here. No claim about real HBM initialization follows from this test.

Control transactions still enter the full-address core directly. The generated control Buffer/adapter has its own regression. This fixture does not yet combine both paths into a complete top-level board simulation.

## Numerical and fault coverage

The shared `test_axi_control_attention.cpp` oracle supplies bounded FP16 Q/K, sliced FP32 accumulation, scale/mask, PWL64 softmax, PV and normalization expectations. It checks every output write against both its arithmetic oracle and a true-exp reference with pre-existing thresholds, including multi-tile continuations and final completion after B response. Read/write backpressure and final BRESP errors remain enabled.

Only the last wrong-BID test is excluded under `FSA_NM37_MEMORY_PATH`. It is retained unchanged in the direct-core regression. With UserYanker between memory and core, a response for an ID with no recorded request cannot be assumed to reach the core's BID guard; its behavior requires separate bounded fault/recovery tests. Excluding this test is a coverage limitation, not acceptance of that fault case.

No PE or arithmetic pipeline is changed. Test cycles include MMIO setup/polling and injected stalls, and are not model throughput or board latency.

## Accepted result

The real-core-through-memory-chain run passed 29 tiles, 17 final jobs and 5 rejection/fault cases. It completed 506 AR transactions, 7,136 R beats, 134 AW transactions, 1,856 W beats and 134 B responses. The 80,487 fixture cycles are not an attention timing benchmark. The C++ true-exp mixed error was 2.57985208e-5 (absolute 2.59773347e-5).

Independent Python checks passed for the first captured 256-value tile: zero mixed error versus the arithmetic oracle and 2.4721220255208287e-5 maximum absolute/mixed error versus FP64 true-exp attention. This capture does not independently cover every shape. Source hashes passed. See [evidence manifest](evidence/nm37-memory-path-checkpoint/manifest.json).

## Reproduction

```bash
bash prototypes/standard_attention/run_nm37_memory_path.sh "$ELAB_RESULT"
# Use the printed result directory:
"$FSA_CONST_PYTHON" examples/standard_attention/verify_mmio_attention.py "$MEMORY_RESULT"
"$FSA_CONST_PYTHON" examples/standard_attention/verify_attention_readback.py "$MEMORY_RESULT"
```

These commands require the cached-toolchain elaboration documented in `prototypes/standard_attention/NM37_INTEGRATION.md`. Outputs are fresh directories; source hashes are checked after execution.

Remaining: real-core plus active XDMA contention, complete generated control/memory wiring, true startup sequencing, unexpected-ID recovery, full-model schedules, Vivado implementation/timing, operator-programmed board verification and pretrained-model inference. No new bitstream is produced here.
