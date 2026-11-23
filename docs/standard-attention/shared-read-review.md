# Shared-read checkpoint acceptance

Baseline: `30f07ce1`. This checkpoint adds a two-owner AXI256 reader router and
connects it to the autonomous attention prototype. Legacy DMA/IFETCH, PE depth,
board sources and historical outputs remain unchanged. This is not production
board integration; local IDs still require crossbar allocation/remapping.

## Problem and implementation

The previous prototype exposed independent Q/K and V read interfaces. Board
memory sharing requires explicit ownership and stable arbitration. In particular,
putting another ID into the existing DMA path is unsafe: the legacy demultiplexer
routes all non-IFETCH responses to its load queue. This change instead keeps the
new readers in a separate namespace and leaves the old path alone.

The new router captures AR payloads, tracks booked versus actually issued
requests, supports one burst per reader and routes R only to its issued owner.
Unexpected IDs are quarantined, not delivered to either reader. Held AR and
issued R transactions remain drainable after a fault. RRESP and RLAST validation
remain the readers' responsibility; routing ownership ends on real accepted RLAST.

Independent review identified a completion-priority race in the first wrapper:
a rogue response accepted in the same cycle as inner completion could publish
success before the registered fault became visible. The final router exposes
combinational `fault_now`; the wrapper uses it to suppress successful completion
and new descriptor acceptance immediately, then retains the sticky fault. Existing
child bus operations are not canceled and may still cause partial memory writes.

## Acceptance layers

1. **Standalone router:** independent owner models exercise simultaneous requests,
   cross-ID response reordering, per-owner backpressure, stable AR, same-cycle
   external AR/R, unknown/unissued/booked-but-not-issued RID, and post-error drain.
   RRESP and malformed RLAST are tested for faithful propagation, not claimed as
   router-diagnosed errors.
2. **Fault-priority wrapper:** a deliberately simplified compute stub makes the
   fault/completion collision deterministic. This verifies wrapper wiring and
   admission/publication priority, not real compute arithmetic.
3. **Full attention:** actual controller, scratchpad, PE, scale/mask, online
   softmax, PV, normalization and output writer operate through the shared read
   router. The unchanged numerical oracle checks wavefronts and written memory.
   A simulation-only adapter serializes the two backing-memory models onto one
   physical AR/R interface; it is not a board module.

Only frozen-source root runs are acceptance evidence. Earlier diagnostic runs
are excluded. Counts, actual directories, source/tool hashes and logs are in
[evidence](evidence/shared-read-checkpoint/manifest.json).

The scheduler completes Q/K preload before V fetch. Thus integrated attention
alone does not exercise concurrent owners; layer 1 provides that coverage.
Conversely the stub test and router traffic are not numerical attention tests.
Unknown-RID injection is covered by layers 1/2, not the full numerical workload.

Mixed error means `abs(actual-reference)/max(1,abs(reference))`, not historical
board RelErr. Limits remain 0.002 against true exp and 5e-7 against the PWL/NR
arithmetic oracle. Failed tasks' partial writes and computed values are recorded
separately from successful outputs. Fixture cycles include stalls, resets and
errors and cannot establish physical frequency, throughput or speedup.

## Frozen root result summary

| Layer | Result |
|---|---|
| Independent routing | 386 AR requests, 3,178 valid response beats, 4 quarantined faults |
| Concurrent routing coverage | 7,125 cycles with both owners outstanding; 243 stalled AR cycles |
| Completion/admission fault gate | 65 checks, 4 RID cases; control-only stub |
| Full attention | 109 successful KV tiles, 30 successful final tasks, 27,392 FP32 output values |
| Numerical accuracy | Maximum true-exp mixed error 2.57985208e-5; absolute error 3.31233497e-5 |

Full attention includes 31 descriptor/context/transport rejection cases and one
quiescent-reset aborted task. The 28,160 observed normalized values include 768
belonging to three failed write-response tasks. AXI memory sees 27,840 values,
including 448 partial failed-task writes. Only 27,392 values are successful outputs.
Python readback independently checks the first completed 256 FP32 values.

## Remaining work

Add production master integration, negotiated ID/address widths, capability and
MMIO descriptor/completion registers, explicit job/host allocation ownership and
reset behavior. Then verify legacy plus new full-system traffic and perform
synthesis/place-and-route before a new image can be generated. No bitstream,
FPGA model execution or standard-attention board performance is claimed here.

## Integration issue found during root rerun

The first fault-now-enabled full run stopped at the B-error fixture before any
write beats. Inspection found that the C++ memory model kept an already-accepted
last response VALID high after the rising edge, even though its own pending flag
was cleared. The router had correctly released that RID at the edge; observing
its combinational error output with stale model inputs then looked like a second,
unissued response. The next normal test step would withdraw VALID before another
edge, so this was not a registered hardware routing failure.

The testbench now refreshes response VALID signals from memory pending flags
after the rising edge and before post-edge state inspection. Stalled responses
remain valid; accepted responses are withdrawn. Numerical thresholds, fault
assertions and hardware routing are unchanged. Both the old independent-port
attention and the new shared-port attention must pass with this corrected model.
The failed diagnostic is retained outside accepted evidence, not relabeled PASS.
