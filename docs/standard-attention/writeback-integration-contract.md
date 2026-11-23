# Memory-fed attention with acknowledged output writeback

This contract describes the isolated integration of the existing controller,
AXI V reader and output writer. It is not a production descriptor interface or
proof of board operation. The independent test results are recorded separately.
The PE arithmetic and pipeline are unchanged.

## Transaction boundary

A `begin_valid && begin_ready` handshake accepts one KV tile descriptor. A query
job can contain several such tiles. Only the final KV tile normalizes and writes
its output; intermediate tiles retain the accumulated numerator and denominator
and must not start the writer. The output address is unused on intermediate
tiles, including when that unused address would otherwise be invalid.

On a final tile, the wrapper checks output alignment and inclusive last-address
overflow locally before forwarding begin to compute. The writer starts only on
a later cycle, after compute descriptor errors have become visible, and command
issue waits for writer startup. Invalid output descriptors therefore precede
any V read or computation. A compute or V descriptor rejected after writer
collection starts must never produce AW/W traffic: the writer buffers the entire
output tile before initiating any write. An accepted descriptor is latched and
subsequent changes on input descriptor pins must not alter the operation.
The `out_*` signals observe the single compute-to-writer transfer; they are not
a second output sink. External `out_ready` is a simulation throttle and the
observed `out_valid` includes writer readiness.

Compute completion, V-read completion and output-memory completion are distinct.
For intermediate tiles, completion joins compute and V completion. For the final
tile, completion additionally requires the writer's final successful B response.
The wrapper must retain short completion pulses, remain busy through delayed
memory responses, and block a new descriptor until the join completes. Merely
accepting the last normalized vector is not successful job completion.

## Memory layout and validity

Input V uses `[feature][16 keys]` FP32 words. Output uses `[feature][16 queries]`
FP32 words, each little-endian. The AXI interface is 256 bits, with at most
16-beat INCR bursts split at 4KiB boundaries. A tile occupies `value_dim * 64`
bytes for supported value dimensions 16, 64 or 128. Output words for invalid query
rows remain at their physical positions and are zero; `out_keep` is not a write
strobe. The writer writes every word of the fixed-size tile.

The host must own the full destination exclusively until whole-job success or
failure recovery. Alignment and address-overflow checks do not establish valid
allocation ownership, HBM capacity, or non-overlap with live inputs. These checks
remain responsibilities of the future production descriptor endpoint.

## Failure and reset

Any computation, reader or writer error prevents successful tile completion and
blocks new work until reset. A late error invalidates the entire destination,
even if earlier bursts have already changed memory. There is no rollback.

Error gating must not withdraw already asserted AR, AW or W requests. The reader
and writer must drain transactions according to their own state machines even
when the compute interface has been blocked. AW and W are independent channels;
W can precede AW, and a delayed B response remains part of the outstanding write.
A local reset cannot cancel those transactions. Reset is allowed only once the
bus is quiescent or as part of coordinated fabric reset. The PE mesh still needs
its documented invalid-input flush after reset. Missing bus responses may wait
indefinitely; this prototype has no watchdog or cancellation protocol.

A final writer may remain in collection after a compute error, without any bus
write having started. It is safe to reset that state once all reader activity
has drained. This is not successful completion and does not permit buffer reuse
without the failure recovery procedure.

## Acceptance scope

The joint test must verify real arithmetic output at memory, delayed final B,
independent AW/W backpressure, descriptor poisoning after acceptance, intermediate
tiles without writes, error responses, and invalid descriptors with no forbidden
memory transactions. A stream numerical check alone is insufficient: validate
AXI W address/byte ordering and reconstructed memory against the same oracle.

This fixture still uses an external SRAM loader and controller command driver.
It does not add a production command decoder, shared HBM crossbar/ID demultiplexer,
real Q/K DMA, host allocation manager, board image or model adapter. Simulation
cycles are fixture behavior, not FPGA execution-time or end-to-end performance.

## Source review

The wrapper review checked the 65-bit output-end calculation, nonfinal address
bypass, staged writer startup, latched descriptors, remembered completion pulses,
and ungated AXI write channels. No blocking issue was found in those paths.
This is a source-level finding; consult the acceptance report for executed
regressions and frozen-source evidence.
