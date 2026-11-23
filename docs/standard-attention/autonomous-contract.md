# Autonomous attention descriptor contract and source review

Baseline: `3a80e6d9`. This checkpoint introduces an isolated RTL top,
`prototypes/standard_attention/autonomous_attention.sv`, which owns Q/K SRAM
preload and LOAD/reserve/DOT command issue. It wraps the existing memory-fed
attention and output writer. This is **not a production MMIO ABI or board
integration**: Q/K reads, V reads and output writes remain separate exposed
AXI interfaces. Neither legacy PE depth nor production frontend routing changes.
Independent source review found no blocking discrepancy against the accepted
inner contracts. Simulation acceptance, frozen source hashes and actual result
counts belong to the checkpoint review/evidence, not to this static review.

## Descriptor acceptance and bounds

One valid/ready descriptor processes one 16-key tile for one query block of at
most 16 lanes. All operational fields are captured together; changing live
inputs after acceptance does not change the running job. `memory_base` and
`memory_limit` are validated at acceptance and are not subsequently used, so
there is no need to retain their live input values. Successful completion echoes
captured `job_id` in `done_job_id` with a one-cycle `tile_done` pulse. There is no
completion FIFO, error-record FIFO or software register interface yet.

| Check before any memory request | Enforced policy |
|---|---|
| Dimensions | Q/K head dimension and V dimension independently 16, 64 or 128 |
| Positions | `query_base <= query_end`; query/key bases at most `0xfffffff0` |
| Fresh/last/empty | Fresh starts at key 0; last equals wide `key_base + 16 >= kv_length`; nonempty key start is below KV length; empty KV uses key 0 |
| Q/K and V spans | 32-byte aligned, sizes `64 * head_dim` and `64 * value_dim`, fully inside caller aperture |
| Output | On last tile only: same alignment and `64 * value_dim` span, inside aperture and disjoint from both current input spans |
| Continuation | Existing unclosed successful context; exact context ID, Q identity, dimensions, causal mode, query range and KV length; key advances exactly 16 |

Every end-address calculation is 65 bits; intervals are half open. Adjacent
intervals are legal. The exclusive aperture limit is itself uint64 and must be
greater than the base. Therefore this frontend intentionally cannot represent
an aperture ending at `2**64`; a tile whose exclusive end carries into bit 64
is rejected, even though the underlying isolated readers can represent an
inclusive last byte of `2**64 - 1`. Python `TileDescriptor.validate()` uses the
same conservative policy. Final output overlap with Q/K or V is rejected;
Q/K and V may overlap because both are read-only, with content correctness the
caller's responsibility. Nonfinal output addresses have no effect and are not
range-checked because no output transaction occurs.

This review compared the checks with `score_finalize.sv` (supported dimensions
and position bounds), `controller_online_softmax.sv` (continuation identity and
33-bit next-key calculation), `controller_attention.sv` (V dimension, fresh/last
and history finality), and `writeback_controller_attention.sv` (output span).
No descriptor guard from these layers was omitted from the prefetch validator.
A rejected descriptor sets sticky error while remaining idle: it starts neither
reader nor compute and emits no SRAM write, AR, AW or W.

Aperture, context ID and Q identity are **trusted caller assertions**, not proof
of an authenticated allocation or unchanged Q contents. Q/K are packed together,
so their buffer address can change across key tiles. The separate Q identity
must remain stable for that logical context. The host must keep data immutable,
retain allocations through completion/drain, and prevent concurrent XDMA/legacy
DMA writes. The aperture is not automatically tied to real HBM capacity or the
board address map; those checks remain a production-integration obligation.

## Autonomous sequencing and completion

The state sequence is `IDLE -> FETCH_START -> FETCH_WAIT -> BEGIN`, followed by
`LOAD -> RESERVE -> DOT` per feature slice and then `WAIT`.

1. Descriptor validation occurs before the Q/K reader is started.
2. Q/K data are completely read and validated before SRAM output begins. Each
   256-bit beat becomes one SRAM row in the established host layout, with Q rows
   reversed within each slice. `qk_done` is asserted after the final SRAM write
   handshake, so BEGIN cannot steal SRAM ownership during preload.
3. BEGIN uses captured metadata. The existing wrapper separately stages V-reader
   and output-writer startup after compute validation.
4. LOAD holds command address `slice * 32`; RESERVE holds one capture reservation;
   DOT holds address `slice * 32 + 16`. Each advances only when its corresponding
   valid/ready handshake occurs. Slice increments only after DOT acceptance.
   Thus capture's `wave_pending`/credit guards, not fixed delays or controller
   busy alone, determine when the next command may issue.
5. WAIT accepts only successful outer `inner_done`. For final tiles that already
   includes last successful AXI B response; for nonfinal tiles it includes
   committed numerator/history. Only then does this frontend update context
   history, release task ownership and emit completion. An error closes the gate
   and prevents this update even if an inner completion signal is present.

There is only one active descriptor and one online context. Fresh may replace
previous history; continuation after a final tile is rejected. Descriptor input
is unavailable while active or faulted. Intermediate arithmetic events cannot
be treated as externally committed task completion. Request/response arithmetic
throttles and output readiness are test controls, not a production scheduler API.

## Faults and reset

Aggregate error suppresses new compute work and new descriptor acceptance. It
**does not mask AXI valid/ready signals** from the readers/writer. Accepted or
already asserted bus transactions must drain, including independent AW/W/B
progress. Q/K response failure suppresses SRAM output and prevents BEGIN. V or
compute failure may leave a reader completing an already-started tile; write
failure invalidates the whole output, even if some bursts reached memory.
There is no automatic retry and no supported continuation after fault.

Reset is legal only after external transactions are quiescent or under a
coordinated fabric reset. Neither absent RLAST nor absent B has bounded recovery
in this prototype. Reset followed by 96 invalid flush clocks is still required
for the unreset PE mesh; `flush` is not runtime cancellation or pause. Error and
busy being sticky is deliberate and must not be confused with bus quiescence.

## Remaining acceptance and production work

The autonomous test must drive only descriptors and AXI memory responses; SRAM
writes and commands are observation points. It must independently check preload,
PE wavefronts, slice arithmetic, final memory output, descriptor mutation,
invalid-zero-traffic cases, context guards, response faults and final-B ownership.
Fresh frozen-source execution is required after any integration fix.

Shared AXI arbitration/owner routing, a default-off production frontend,
capability/MMIO registers, host allocation lifetime, legacy IFETCH/DMA regression,
full board implementation and real-model validation remain separate gates.
No new bitstream or physical performance follows from this contract review.
