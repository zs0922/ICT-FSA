# Shared-read transport and attention reproduction

This prototype combines Q/K and V reads onto one 256-bit AXI read master.
The output AW/W/B interface is unchanged. It preserves the production DMA and
IFETCH path, board configurations and existing PE depth.

Run from the repository root:

```bash
# Independent two-owner traffic, ID routing, backpressure and error drain.
bash prototypes/standard_attention/run_attention_shared_read.sh
# Error/completion collision using a deliberately simplified compute stub.
bash prototypes/standard_attention/run_shared_fault_gate.sh
# Full real-controller/SRAM/PE attention, through the shared read router.
bash prototypes/standard_attention/run_shared_attention.sh
# Replace the directory with the fresh result path printed by the full runner.
"$FSA_CONST_PYTHON" examples/standard_attention/verify_attention_readback.py /tmp/fsa-shared-attention.XXXXXX
```

The first two tests require Verilator and g++. The full test uses the same
Scala/Chisel/firtool/bootstrap JAR and Python-NumPy environment as
[AUTONOMOUS_ATTENTION.md](AUTONOMOUS_ATTENTION.md). Each runner creates a new
result directory and verifies source hashes after execution. No board programming
or dependency downloads occur.

`shared_autonomous_attention.sv` is the actual integration wrapper. Its local
ARID/RID 0 and 1 identify Q/K and V within a separate master namespace; these
are not production DMA/IFETCH or physical HBM wire IDs. A one-entry AR buffer
holds grants stable and permits at most one outstanding burst per owner.

`shared_attention_test_shell.sv` is simulation-only. It exposes the two existing
backing-memory models to the unchanged numerical test while serializing their
traffic onto one actual AR/R interface. The selected R beat stays locked during
backpressure. The runner generates a C++ class alias to reuse the original
oracle without changing its numerical or cycle checks. The memory-model shim
is not a second hardware port or a board component.

Current autonomous Q/K preload precedes V fetch, so the full attention test does
not demonstrate two simultaneous outstanding reads. The independent router test
covers both owners concurrently, cross-ID response ordering, independent readiness,
unknown/unissued IDs and preservation of held AR after a fault. RRESP and early/
late RLAST pass unchanged to the readers; the router does not duplicate reader
length/response validation.

A routing fault suppresses descriptor admission and successful completion,
including the cycle the bad response is accepted. It does not cancel an already
committed bus operation or undo output writes. The compute-stub test isolates
that priority rule; it is not arithmetic or production frontend verification.
Reset requires bus quiescence or coordinated fabric reset, followed by the
existing mesh flush sequence.

See [contract](../../docs/standard-attention/shared-read-contract.md) and
[acceptance](../../docs/standard-attention/shared-read-review.md). Shared board
interconnect/ID remapping, MMIO, host resource ownership, full legacy regression
and physical implementation remain pending. This milestone produces no bitstream
or real-model/board performance result.
