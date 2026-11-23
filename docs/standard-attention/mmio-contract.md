# Experimental AXI-Lite attention frontend

This contract describes the isolated `attention_mmio.sv` frontend. It does not
assign a production BAR offset, modify the legacy FSA DMA/IFETCH register map,
or establish board-level MMIO reachability. No FPGA programming or new bitstream
is implied. The descriptor still invokes one KV tile, with the existing
attention numerical, aperture and context restrictions.

## Registers and descriptor words

AXI-Lite data width is 32 bits. Offsets below are relative to this isolated
frontend. Read/write accesses must use aligned supported addresses.

| Offset | Meaning |
|---|---|
| `0x00` | Read-only capability `0x53413031` (SA01) |
| `0x04` | Read-only interface version 1 |
| `0x08` | Status: bit 0 busy, bit 1 descriptor pending, bit 2 done, bit 3 error |
| `0x0c` | Command: full-word write 1 = START; full-word write 2 = ACK |
| `0x10` | Submitted job ID |
| `0x14` | Completed job ID |
| `0x18` | Error code: 1 core error, 2 unexpected completion, 3 completion ID mismatch |
| `0x80..0xe4` | 26 descriptor shadow words, read/write subject to idle ownership |

Command writes require all four WSTRB bits. Combined START/ACK and other values
are rejected; there is no reset/cancel command. Shadow writes apply WSTRB per
byte. Reserved words and unused high dimension/flag bits must be zero for START.

| Word index | Contents |
|---|---|
| 0, 1 | Head dimension, V dimension; low 8 bits only |
| 2 | `fresh`, `last_tile`, `causal` in bits 0, 1, 2 |
| 3, 4, 5, 6 | Query base, query end, key base, KV length |
| 7/8 | Q/K packed address, low/high uint32 |
| 9/10 | V packed address, low/high uint32 |
| 11/12 | Output address, low/high uint32 |
| 13/14 | Memory aperture base, low/high uint32 |
| 15/16 | Exclusive memory aperture limit, low/high uint32 |
| 17/18 | Q identity, low/high uint32 |
| 19, 20 | Job ID, context ID |
| 21..25 | Reserved; zero |

Software must not infer support from an address merely responding: first check
both capability and interface version. Descriptor semantic validation belongs to
the autonomous core; the MMIO frontend checks encoding and submission state.
A successful START bus response means submission was accepted into the frontend,
not that the core or attention task completed. The core's valid/ready acceptance
and final successful completion remain separate events.

## AXI-Lite ownership and events

AW and W are accepted independently into one-entry buffers, including W-before-AW.
A register write commits once only when both buffered halves exist and the B
response slot is available. BVALID and BRESP must remain stable until BREADY;
backpressure must not replay a register side effect. Read response data and RRESP
are likewise captured and held, rather than continuously changing with status.

START snapshots all 26 shadow words into the pending descriptor. The descriptor
payload and VALID remain stable until the core handshake. Pending, active,
unacknowledged-done or error state rejects new START and shadow writes. The host
cannot mutate an in-flight descriptor or silently overwrite a completion. ACK
only clears a completed idle successful event; it cannot clear a core or local
protocol error, cancel a descriptor, or reset in-flight AXI traffic.

Completion is recognized only for an active task (or a descriptor accepted on
the same edge), and its ID must match the submitted job. Unexpected or mismatched
completion becomes sticky error. Core error has priority over successful
completion. A fault while a descriptor is already pending does not withdraw its
VALID; it remains a committed transfer until accepted or coordinated reset. This
may remain blocked forever if the core never becomes ready: software must not
assume ACK is a recovery mechanism.

There is no soft reset. External reset must follow the enclosing design's bus
quiescence/coordinated-fabric-reset requirements, followed by the required mesh
flush. AXI-Lite transaction completion is not evidence that data-plane memory
transactions are drained.

## Validation and integration boundaries

Independent tests must check AW-before-W, W-before-AW, simultaneous channels,
independent B/R backpressure, byte strobes, bad offsets/commands, descriptor
snapshot retention, pending/active write rejection, matching and mismatched
completion, unexpected completion, same-edge acceptance/completion, error priority
and ACK restrictions. A control-only core fixture can establish frontend
protocol behavior but does not validate real attention arithmetic or board timing.
Connecting this frontend to the real shared-read attention core, host packing,
full-system legacy regression and board-level routing remain separately accepted
steps. Production address translation and allocation ownership remain unresolved
by this local register map.

## Independent source and host-layout review

Review of `attention_mmio.sv` confirms separate AW/W holding registers and one
paired-write commit. Because neither holding slot accepts while full and B is
held, a write response stall cannot duplicate START or pair data with the next
address. AXI-Lite reads have no clearing side effects and capture old register
state when a read and write/event occur on the same edge; software polls again
to observe a new event. CTRL reads return OKAY with zero. Unsupported accesses
return SLVERR, including ACK attempted in error; they are not reported as a
successful reset.

Descriptor scalar fields, flags, all six low/high 64-bit fields, IDs and five
reserved words match `examples/standard_attention/mmio.py` exactly. The Python
client validates descriptors before writing, explicitly checks capability and
version, preserves in-flight ownership across exceptions, checks completion ID,
and updates its previous successful context only after acknowledged completion.
Timeout poisons reuse and does not release allocations or cancel hardware.
Its abstract transport must provide ordered operations and report failed write
responses; this is not yet equivalent to ordinary XDMA mmap stores, which do not
provide that error-reporting contract.

`core_done` is a one-cycle event. Holding it high after completion would correctly
be treated as an unexpected second completion. Job IDs are caller-selected
32-bit values; no uniqueness is enforced after ACK, so software must retain
exclusive ownership rather than treating an ID as authentication. The frontend
has an eight-bit local address port; production logic must decode the containing
page correctly instead of truncating arbitrary addresses into this window.

## Real-core structural wrapper and evidence limits

`mmio_shared_attention.sv` connects the frontend's captured descriptor fields
and valid/ready handshake to the real shared-read autonomous datapath. Core
busy, error, completion and completed job ID feed the frontend event logic.
Arithmetic request/response enables are constant all-ones, and final-output
readiness is constant enabled; the real output writer and final B-response
completion remain in the path. Debug observation ports are intentionally open.

The wrapper's top-level `busy`, `tile_done` and `protocol_error` pins currently
report **datapath** state, not the complete MMIO mailbox state. Pending submission,
unacknowledged completion and local frontend errors must be observed through
STATUS. Feeding an aggregate mailbox-busy signal back into the frontend's
`core_busy` input would create an ownership deadlock and is not this wiring.

`lint_mmio_shared.sh` checks current wrapper/frontend/shared RTL connections
against the prior accepted generated arithmetic RTL. It verifies prior source
hashes and generated RTL hashes, then records/verifies the exact files passed
to lint. This is structural lint with reused generated artifacts, not fresh
Scala elaboration, real-core runtime acceptance, synthesis or board verification.

The independent frontend runtime fixture now includes pending-descriptor error
without VALID withdrawal, same-edge descriptor acceptance and matching completion,
START write commit colliding with unexpected completion, and ACK commit colliding
with a core error. The cross-language descriptor capture uses job ID 73 and
context ID 91; Python comparisons must set those fields explicitly rather than
using the generic unit-test fixture's different IDs. That comparison validates
the 104-byte descriptor wire layout, not attention calculation.
