# Experimental full-AXI32 to SA01 AXI-Lite control bridge

This isolated bridge prepares a board control connection; it does not connect the
production XDMA endpoint, change the legacy register map, or establish board
CDC/reset correctness. Full numerical datapath simulation remains a separate
evidence layer. The proposed local SA01 page is a bridge parameter, not an
assertion that the complete elaborated board map is already conflict-free.

## Supported request subset

The upstream interface has 64-bit byte addresses, 32-bit data and 4-bit IDs.
The downstream SA01 AXI-Lite interface has 8-bit local addresses and no IDs.
The initial supported request subset is one aligned 32-bit beat (`LEN=0`,
`SIZE=2`), FIXED or INCR burst encoding, and no exclusive lock. PAGE_BASE is
256-byte aligned (default `0x9000`). Only an address inside that exact full-width
page can be reduced to its low eight bits. High-address aliases must fail;
dropping high address bits before decode is not permitted.

For writes, AW and W may arrive independently. The bridge must buffer the
complete candidate single-word transaction and validate address attributes and
WLAST before issuing either downstream AW or W. This prevents a malformed START
write from reaching the register endpoint before the bridge discovers a later
protocol error. Valid WSTRB is forwarded; partial or invalid command semantics
remain the SA01 endpoint's checks. AXI IDs are captured from AW/AR and returned
with the corresponding B/R response, never inferred from live input pins.

Downstream AW/W are independent and irrevocable once offered. B and R payload,
response and IDs stay stable while upstream backpressure holds VALID. Captured
read/write descriptors cannot be replaced by later requests until their respective
ownership slots are available. No event or command may be repeated because a
response stalls.

## Unsupported and malformed transactions

Unsupported writes produce no downstream Lite traffic. The bridge consumes
exactly `AWLEN + 1` upstream W beats, then returns SLVERR with the captured AWID.
WLAST does not shorten or extend that drain count. Any WLAST mismatch against
the expected position sets a sticky framing fault; after the current declared
burst is drained and errored, write ingress remains closed until coordinated
reset. Reads remain available. Unsupported reads return
exactly `ARLEN + 1` zero-data SLVERR beats, all with the captured ARID, and RLAST
only on the final declared beat. Unsupported or misaligned addresses must never
partially access a valid register page.

For the supported one-beat write form, WLAST must be one. A missing WLAST yields
an error rather than a downstream commit. For unsupported multi-beat requests,
early or missing WLAST is not an invitation to reinterpret the transaction
length. This is a strict **declared-length drain** policy, not a general protocol
resynchronizer. A malformed master that stops after early WLAST may leave the
bridge waiting indefinitely. Extra beats beyond the declared count are not part
of the completed request and are not accepted as a subsequent write after the
framing fault. Continuing after such a protocol violation requires coordinated
recovery. Unsupported attributes with correct framing do not by themselves
poison later transactions.
No success is fabricated to cancel outstanding traffic.

The bridge may locally reject unsupported AXI attributes with SLVERR. A supported
request that reaches SA01 still returns the endpoint's actual response; unsupported
SA01 offsets, forbidden START/ACK states and bad strobes remain visible to the
caller. A successful B acknowledges the register write, not attention completion.

## Reset and startup ownership

Reset is not runtime cancellation. Captured upstream transactions, asserted
Lite requests and pending B/R responses must be quiescent or coherently reset
with their endpoints. The bridge alone cannot guarantee that an already-written
START did not launch memory traffic. Existing guarded attention startup must
prevent premature control acceptance; whether that is enforced by upstream
gating or downstream backpressure must be explicit in the eventual wrapper and
its tests. Board clock converters and reset release synchronization are not
provided by this protocol bridge.

## Acceptance requirements and scope

Independent transport tests must check AW-before-W, W-before-AW, simultaneous
channels, full-width page aliases, first/last page words, unsupported LEN/SIZE/
BURST/LOCK/alignment, WLAST errors, 256-beat rejected bursts, captured IDs,
response stalls and no downstream side effects for rejects. Read reject tests
must count every error beat and final RLAST. Write tests must count declared
beats before B becomes available; they must not quietly shorten a burst when
WLAST is wrong.

A bridge connected to the real SA01 register block can additionally verify actual
capability/version reads, descriptor word writes, START/STATUS/ACK semantics and
endpoint error propagation. If that fixture uses a control-only core, it is
register-integration evidence, not attention arithmetic execution. Production
master/xbar negotiation, page uniqueness, CDC/reset, and full accelerator runtime
remain separate gates.

## Independent source review and real-attention connection

Source review of `attention_control_bridge.sv` found no blocking defect in the
implemented contract. Write collection uses separate address/data holding slots;
the final single-word validation precedes both downstream VALID signals. Nine-bit
remaining counters represent 256 declared beats. A framing fault keeps the
current address ownership while draining its declared data, then closes new
write ingress without blocking the independent read state machine. Read-error
RLAST follows the final remaining beat. Downstream zero-latency responses can
be backpressured until the bridge's sent/address state is ready, preserving the
AXI requirement to hold a response rather than dropping it.

The new `axi_control_attention.sv` connects the bridge to the real
`guarded_mmio_attention` subsystem, not a register stub. Full upstream addresses
reach the bridge unchanged; initialization gates both full-interface request
VALID and visible READY. The real-core runtime driver writes page-relative
addresses through base `0x9000`, rotates all 16 control IDs, checks BID/RID/RLAST,
and polls STATUS through the bridge. High-address aliases of START and capability
and a neighboring-page START are rejected before work begins. Numerical/output,
physical aperture and wrong-write-ID cases retain their existing independent
oracles and failure accounting. Fresh runner hashes include this bridge, wrapper,
real core dependencies and test source; the test does not drive an internal
descriptor bypass.

The top's `busy`/`protocol_error` remain accelerator/guard signals: they do not
summarize control-bridge buffering or its local sticky framing fault. A bridge
framing violation is visible through the error bus response and closed write
ingress, not necessarily through SA01 STATUS. Software must handle the control
transport error and coordinate recovery rather than continue based on STATUS.
Likewise reset quiescence must account for held control AW/W/B/AR/R in addition
to accelerator memory transactions; a datapath busy=0 alone is insufficient.

Standalone bridge tests cover invalid maximum-length bursts, independent AW/W
arrival, response stalls, high-address aliases, captured IDs, byte strobes and
Lite error propagation. Unless explicitly listed in the acceptance evidence,
they do not establish simultaneous read/write contention coverage or board
interconnect behavior. The integrated real-core workload supplements the
transport tests; neither replaces production negotiation, CDC or physical timing.
