# Attention memory writeback integration review

Baseline: `0b16bad5`. New opt-in wrapper and unified generator connect the
memory-fed attention prototype to the previously accepted AXI output writer.
Production RTL/default board configurations and PE pipeline depth are unchanged.
No push, programming, model download or physical implementation is performed.

## What changed

Previously the complete attention test ended when normalized stream values were
consumed. The new wrapper sends that stream to a full-tile writer and retains
ownership until both compute (including V fetch) and the final write response
complete successfully. Nonfinal KV tiles update history without starting writes.
The final output address is latched at acceptance; a misaligned or overflowing
range is rejected before forwarding begin to compute or issuing V reads.

The `out_*` interface is a simulation observation/throttle of the single
compute-to-writer transfer, not a second sink. Production integration will remove
this test-facing control and use the writer's actual backpressure.

## Acceptance method

The test retains the real MatrixEngineController, synchronous BankedSRAM,
InputDelayer, PE array, FP32 sliced QK accumulation, scale/mask, online PWL64
softmax, FP32 PV and final normalization. Q/K preload and command issue still come
from the testbench; V arrives only through AXI read responses. The AXI write
model validates addresses, bursts, strobes and every accepted W word against the
independent PWL/FP32/reciprocal arithmetic oracle. First-task memory and expected
bytes are exported for a separate Python decode comparison.

The mixed true-exp reference uses the same FP32 sliced/scaled scores and FP32 V;
it is not an unrestricted full-precision model reference. Limits are inherited
from the previous tests: 5e-7 mixed error versus the arithmetic oracle and 0.002
versus true-exp. No thresholds are selected after observing this run. The long-history case holds
one query block (at most 16 query lanes) across 64 KV tiles; it is not a full
1024-query model inference. Numerical acceptance remains within the documented
normal/zero arithmetic domain, not general IEEE special-value support.

Completion checks require the last successful B, not just all W data. Tests must
preserve busy ownership during backpressure, block competing commands, discard
failed destinations and drain memory before resetting. Read/write responses are
behavioral slaves; this does not validate the real HBM crossbar or ID routing.

## Remaining integration

[Interface contract](writeback-integration-contract.md) and
[reproduction commands](../../prototypes/standard_attention/WRITEBACK_CONTROLLER_ATTENTION.md).
Production job descriptors, allocated-span checks, Q/K loading, shared memory
arbitration, host-visible completion and full accelerator regressions remain
necessary before implementation and board testing. There is no new bitstream or
real-model result from this simulation checkpoint.


## Frozen-source results

Root run `/tmp/fsa-writeback-controller-attention.DE1iKP` exited zero and all
post-run source hashes passed. See [archived evidence](evidence/writeback-integration-checkpoint/manifest.json).

| Accepted observation | Result |
|---|---:|
| Completed KV tiles | 106 |
| Successful final attention jobs | 32 |
| Output FP32 words belonging to successful jobs | 26,112 |
| Rejected descriptor/response cases | 17 |
| Write bursts / B responses, including injected errors | 245 / 245 |
| Actual write words, including failed/reset side effects | 26,816 |
| Maximum true-exp mixed / absolute error | 2.59933216e-5 / 3.31233497e-5 |
| First successful task, Python decode versus arithmetic oracle | 256 values, zero measured difference |

The 27,376 observed stream words include 1,264 discarded words: 240 from a reset
with the final stream beat stalled, 768 from three B-error jobs and 256 from a
reset requested during writeback. Eight aborted/discarded tiles are not counted
as successful jobs. Fixture cycles (131,684) are not throughput measurements.

Tests inject B errors at the first, middle and last bursts; the last case asserts
that all W data were transmitted while completion still remained suppressed.
Misaligned and overflowing V/output addresses, nonfinal tiles with deliberately
invalid unused output addresses, stalled output, late numeric errors and reset
recovery are covered. The reset helper drains outstanding bus requests before
asserting reset; this is not proof that arbitrary asynchronous local reset is safe.
A separately corrupted readback was also rejected by the Python comparison tool.
No change to the established arithmetic or its thresholds was needed.
