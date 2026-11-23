# Experimental physical-address, startup and write-ID guards

These are isolated preparation blocks for later board integration. Their
acceptance does not establish an NM37 bridge, address map, CDC/reset wiring,
physical timing, new bitstream or board test. Legacy production DMA/IFETCH and
the previously accepted MMIO/core top remain unchanged at this stage.

## Physical descriptor admission

`attention_board_guard.sv` validates descriptor spans before dispatch or any
address-width narrowing. Default parameter region is `[0, 0x10000000)`, a
conservative 256 MiB **prototype parameter**, not proof that the board allocator
has reserved that region. Parameters may be overridden explicitly; base must
be below the exclusive limit. Invalid parameter ranges reject every descriptor.

Q/K and V spans are always checked. Q/K uses `64 * head_dim` bytes and V uses
`64 * value_dim`. Final output uses the same size as V; nonfinal descriptors do
not access output and ignore that field. Dimensions must independently be
16/64/128 and each accessed address must be 32-byte aligned. All end additions
and limit comparisons retain 65 bits, so high address bits are rejected rather
than truncated into low memory. An exclusive end of `2**64` cannot fit the
uint64 physical-limit parameter and is rejected conservatively. Exact end equal
to a representable limit is permitted.

This pure combinational guard does not replace the existing autonomous validator:
context/position/causal semantics, output overlap and the caller allocation span
are still checked there. Both validators must accept, producing the intersection
of fixed physical reachability and caller-declared allocation. Neither proves
allocation authenticity or protects memory against concurrent XDMA writes.
The guard is not an AR/AW VALID gate: removing an already-offered transaction
would violate the bus contract. Admission must reject before any side effect.

## Automatic 96-cycle startup

`attention_startup_guard.sv` holds `flush=1`, `ready=0` during reset and for
96 complete rising edges after synchronous reset release. The counter starts
at zero and asserts initialized on the edge whose old count is 95; therefore
the datapath samples flush high on that 96th edge, and new control requests may
be admitted afterward. It stays initialized until reset is asserted again.
The containing wrapper must close AXI-Lite AW/W/AR acceptance until ready and
must wire flush to the unreset PE pipeline, rather than rely on a host delay.

This sequencer does not drain memory traffic and does not make local reset safe
while external requests are outstanding. Reset still requires bus quiescence or
coordinated fabric/core reset. Runtime lock loss, PCIe reset and board clock-domain
crossing behavior require the later board-level design and verification.

## Write-response ownership

`attention_write_id_guard.sv` serves the existing single-outstanding writer.
Local AWID is fixed to zero in a two-bit test interface; actual crossbar ID
remapping must be explicit in later board integration. AW and W forward
transparently, preserving independent arrival and backpressure. No aggregate
fault may withdraw already asserted AW/W.

A B response belongs to the writer only if AW and the final W beat have been
accepted, including same-cycle acceptance, and BID is zero. Valid responses
retain BRESP and writer backpressure. Wrong-ID, premature or unsolicited B is
consumed without delivery, raises combinational `fault_now` and sticky error,
and does not retire the true write transaction. A later correct B may drain
that transaction; aggregate error must still prevent success publication.

The guard deliberately does not count all W beats, compare AWLEN with WLAST,
or validate WSTRB. The accepted output writer owns those semantics. It is not
a general multi-outstanding AXI write interconnect. Duplicate AW or final-W
acceptance while the corresponding ownership flag is already set is a protocol
fault. Missing correct B may require coordinated recovery; an invalid B is not
a cancellation acknowledgement.

Independent review identified a quiescence edge case: tracking only AW and final
W overlooks a nonfinal W accepted before AW followed by a gap. The implementation
therefore also tracks any accepted W until a valid B retires the write, so busy
cannot fall during that partial write. Tests must exercise the gap explicitly.

## Verification and next integration boundary

The physical tests must cover each supported dimension, both edges of zero/nonzero
regions, unaligned inputs, high-address/carry rejection, invalid parameters and
nonfinal output behavior. Startup tests must check the first and 96th post-reset
edges, persistence and reset restart. Write-ID tests must cover W-before-AW,
AW-before-W, partial-W gaps, independent stalls, valid/error BRESP, early/wrong/
duplicate B, same-edge completion, sticky error, and preserved committed traffic.

A future guarded MMIO wrapper must consume a physically invalid descriptor as an
error without dispatching it, close control ingress during startup, merge BID
`fault_now` into MMIO error and same-cycle completion suppression, and preserve
bus drainage. Passing individual guards alone does not validate those connections.
Production full-AXI/Lite adaptation, page decode, ID-width negotiation, CDC/reset,
HBM startup interaction, legacy isolation and synthesis remain separate gates.

## Guarded real-core wrapper review

`guarded_mmio_attention.sv` is a new isolated top; it leaves the earlier
`mmio_shared_attention` and production NM37 harness unchanged. Physical-invalid
pending descriptors are consumed locally and latch an error, but their VALID
never reaches the autonomous core. This consumption is not a successful core
acceptance. The fixed physical check and existing caller-span/context checks
therefore both precede memory side effects.

Initialization gates both incoming AXI-Lite VALID and externally visible READY.
The automatic flush is internal, so a host cannot bypass the 96-edge sequence.
BID guard sticky error and combinational `fault_now` join public/core error and
suppress completion in the same cycle. Descriptor admission closes on aggregate
fault. These connections have no combinational ownership loop and do not gate
already-active AXI forward or response channels.

**The selected fault policy allows an already-started bounded tile to continue
its memory work.** A quarantined wrong BID followed by the legitimate BID can
allow the inner output writer to issue later bursts of that same tile. Likewise
an already-started reader can finish its tile. The wrapper blocks new descriptors
and successful completion; it does not promise cancellation at the current burst
boundary. All resulting output is invalid and allocations remain owned through
external quiescence/recovery. This avoids withdrawing offered transactions and
must not be described as accepting only pre-fault bus handshakes.

The guarded runtime fixture retains successful MMIO/numerical cases, adds three
out-of-physical-region address cases despite a forged larger caller aperture,
and injects a wrong final BID. The wrong-ID case deliberately ends without local
reset because the true outstanding response has not returned. Its observed
external W/B traffic is a failed side effect, not a successful writer response or
a counted successful task. Standalone write-ID tests separately demonstrate
subsequent correct-response drainage. Full integration remains simulated and
uses no real board interconnect.
