# AXI V-fetch integration review

Baseline: `db992186`. This checkpoint introduces `AttentionValueFetch` as an
uninstantiated production-candidate class and connects it to the real-controller
attention simulation through a new wrapper. Legacy AXI4FSA, DMA, ISA, NM37
harness and prior builds are unchanged. No board connection or programming occurs.

## Design decisions and issues found

The source audit confirms NM37 uses a256-bit FSA memory path and shares HBM AXI00
with host XDMA. Existing scratchpad loads are FP16 raw transfers, not a valid
FP32 V source. The new reader instead assembles each512-bit V feature from two
AXI beats, buffering the entire tile before exposing it to PV. It uses one
outstanding burst with4KiB splitting and response validation. This favors a clear
correctness boundary; it is not yet a tuned prefetch engine.

Review found that starting compute and memory simultaneously could read V for a
compute descriptor that was rejected at the same edge. The wrapper now latches
address/dimension, waits for compute validation, then starts memory. Commands are
held until the reader descriptor has also been accepted. Tests require zero AR
for invalid compute descriptors. Later runtime faults do not withdraw existing
AXI requests; a started fetch finishes its bounded tile and blocks output.

Unified elaboration removed constant ARSIZE/ARBURST child ports, initially causing
a compile error. The fixed256-bit wrapper now drives the protocol constants5 and1
explicitly, while the reader's standalone interface remains unchanged. An early
testbench revision clocked the design before its initial reset when checking bus
quiescence; the test was corrected to reset immediately at initialization and
only drain before subsequent resets. These diagnostic runs are not acceptance.

A separate read-only review checked burst geometry, error draining, descriptor
latching, staged startup and completion ownership. It also documented the future
ID-routing and output-writeback requirements in the [production audit](production-integration-audit.md).

## CPU layout contract

`pack_values` accepts CPU FP32 `[key, feature]` inputs, produces little-endian
`[tile, feature, key_lane]` bytes and pads tail keys with positive zero. Three
unit tests cover21 size/dimension combinations through1024 keys, noncontiguous
inputs, signed zero and rejection of incorrect types/shapes/nonfinite/subnormal
values. It performs no FPGA calls, device-memory allocation or implicit conversion.
Packing time must be included in a later end-to-end performance measurement.

## Scope and next gate

[Commands and detailed protocol](../../prototypes/standard_attention/MEMORY_CONTROLLER_ATTENTION.md).
The memory is a behavioral AXI slave in simulation, not HBM board measurement.
The integrated wrapper is256-bit but still uses64-bit test addresses; production
must enforce the actual aperture and allocated buffer ranges. There is no
MMIO job endpoint, crossbar wiring, result DMA, write-response completion, full
accelerator regression or new bitstream. Next implement the optional production
embedding/descriptor and output path, preserving legacy defaults and testing
shared memory ownership before physical implementation or real models.


## Independent acceptance

| Frozen-source run | Result |
|---|---|
| Reader 64 / 256 / 512 bits | Each: 19 successful jobs, 20,992 FP32 output words, 10 rejected cases |
| Complete memory-fed attention, AXI256 | 102 completed key tiles, 28 final tasks, 10 rejected cases |
| Successful final output words | 25,088 |
| Maximum mixed / absolute error against true-exp reference | 2.57985208e-5 / 3.31233497e-5 |
| CPU V packing | 3 tests; 21 shape combinations plus invalid inputs |

All four RTL runners exited zero and verified unchanged source hashes. The
integrated run is `/tmp/fsa-memory-controller-attention.2sfI7n`; its evidence is
archived in [the manifest](evidence/memory-attention-checkpoint/manifest.json).
The 25,328 observed final words include 240 discarded during reset testing;
four aborted tiles are not successful jobs. The AXI model served 536 bursts and
55,072 FP32 words including aborted traffic. Fixture cycles are not a throughput
measurement. The mixed metric is `abs(actual-reference)/max(1,abs(reference))`,
with a predeclared 0.002 limit; the reference uses the same FP32 sliced/scaled
scores, not an unrestricted full-precision model reference.
