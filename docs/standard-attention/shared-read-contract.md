# Shared attention read-port contract

This isolated prototype consolidates autonomous attention's Q/K and V reads into
one AXI256 read interface. It does not change production DMA, IFETCH, MMIO,
board interconnect or PE depth. Output writes remain a separate interface.
Acceptance results and frozen hashes are recorded separately; source inspection
alone is not a simulation or physical implementation result.

## Local identities and ownership

The read router has two clients, Q/K and V, and supports at most one outstanding
burst per client, two in total. Its external ID field is two bits wide:

| Local ARID/RID | Owner |
|---|---|
| 0 | Q/K reader |
| 1 | V reader |
| 2, 3 | Invalid in this prototype |

These IDs belong to the **new isolated master**, not the existing production
master. In production DMA, ID 0 currently identifies tensor traffic and ID 1
IFETCH; the legacy response path sends every non-IFETCH ID to the load queue.
This prototype must not simply be inserted into that response path or assume
that a local ID equals the ID seen by HBM after crossbar master-prefix remapping.
Production integration must reserve/disambiguate a separate master namespace or
explicitly redesign and verify the legacy arbiter/demultiplexer.

A one-entry AR buffer captures owner and all AR payload fields at the client
handshake. That event reserves the owner, preventing another burst for the same
client. External ARVALID and payload remain stable until ARREADY, even if a
router fault is detected later. Once external AR handshakes, the corresponding
owner is issued and may receive responses. Responses for the two legal issued
IDs can interleave and complete out of order across IDs. Each response is routed
only to its owner, and external RREADY follows that owner's RREADY; one client's
backpressure must not be replaced with the other's readiness.

The owner remains reserved through the **actual accepted RLAST**. Buffer
acceptance alone does not authorize a memory response; a response before the
external AR handshake is unexpected. Same-cycle external AR acceptance and its
first R response are permitted and require explicit handling.

## Errors, completion and reset

The router treats an unknown RID, or a RID with no externally issued request,
as a routing fault. It consumes that unexpected response without delivering its
data to either reader, sets sticky error, and blocks new client AR acceptance.
A buffered client AR that was already accepted still progresses externally;
valid responses for already issued owners remain routable after error so those
transactions can drain. A wrong-ID response is not evidence that the true owner's
transaction ended: that owner stays reserved until a correct RLAST arrives or a
coordinated fabric reset occurs.

Burst length and RRESP checking remain in the established Q/K and V readers.
The router does not stop new bursts merely because a reader or arithmetic unit
reports an error: an already-started reader may finish its bounded tile, as in
the previous wrapper. The outer task gate prevents new descriptors/compute work.
This differs from a router ownership fault, which blocks new client acceptance
while preserving already buffered/issued transactions.
The router does not duplicate their beat counters. Early/late RLAST and non-OKAY
responses therefore remain visible to the owning reader; that reader poisons
the tile and drains as specified by its existing contract. Releasing routing
ownership on a real RLAST is separate from declaring the reader's data valid or
the attention task successful. Software may only use outer successful task
completion, including final output B responses, as success.

No local reset may erase external transactions. Reset requires external bus
quiescence or coordinated fabric reset. A missing correct RLAST can keep the
router busy forever; there is no timeout-based cancellation or fabricated
completion. Following reset, the enclosing attention mesh still requires its
96 invalid flush cycles. Host allocation ownership and immutable inputs remain
caller responsibilities; arbitration alone provides neither.

## Validation boundaries

The standalone router test must exercise simultaneous client requests, both
IDs outstanding, reverse completion/interleaved responses, independent
backpressure, held AR payloads, zero-latency response, unknown/unissued IDs,
post-error drainage and preservation of a buffered AR across a fault. It must
check that data never reaches the wrong client and that no unaccepted request
creates an issued owner.

Full shared-port attention testing must additionally retain autonomous
preload/command/PE/numerical checks and compare actual written memory output.
Q/K preload naturally precedes V reads in the current scheduler; passing that
workload alone does not test both outstanding owners, so isolated concurrency
coverage is essential. Likewise the router's transport tests do not replace
reader RRESP/RLAST arithmetic rejection tests or task-final-B tests.

There is no production resource/timing result, board test, new bitstream or
real-model claim at this gate. Board AXI ID remapping, reset/CDC, shared legacy
traffic and full-system regression remain later work.

## Independent source inspection

`attention_shared_read.sv` was inspected for per-owner reservation, external
issue bookkeeping and same-cycle state updates. A client cannot rebook while
its outstanding bit is set. Held AR cannot be replaced in its external handshake
cycle. If AR acceptance and its final response occur together, the later clear
of `issued`/`booked` correctly wins over issue. A different owner can be booked
while a prior owner completes without losing either state update. Unexpected
R can coincide with a new local AR acceptance; that newly booked request is then
still honored after the fault. No blocking source issue was found. These checks
do not substitute for the independent randomized simulation.

## Shared wrapper and simulation adapter

`shared_autonomous_attention.sv` connects the two autonomous reader ports to
this router and exposes a single AR/R channel. Router error joins the public
error/busy status and blocks new descriptor admission and success publication.
It does not reset or cancel inner transactions or already-running computation;
faulted jobs may still have memory side effects, whose output must be discarded.

`shared_attention_test_shell.sv` is simulation-only. It retains the earlier C++
Q/K and V backing-memory models behind an address-ID demultiplexer and a single
R multiplexer. Thus the numerical oracle is reused without bypassing the router.
The adapter allows at most one AR and one R beat per cycle and locks a stalled
R choice until acceptance. It prefers Q/K when both model responses are ready;
it is not a fairness model of a real memory controller. The actual scheduler's
Q/K-before-V ordering makes independent standalone router concurrency tests
necessary. The full attention regression does not inject unknown RID through
this adapter; standalone tests cover those routing faults separately.

## Same-cycle routing fault priority

Independent review identified that checking only the registered router error
could allow an already-high inner completion pulse to be published on the same
edge that an unexpected RID response was accepted. The revised router exports
`fault_now = !reset && RVALID && RREADY && !response_owned`. The shared wrapper
includes this combinational event in public error/busy and immediately suppresses
both descriptor admission and `tile_done`. Sticky error takes over after the
edge. Already committed AR and response drainage are unaffected.

Source re-review confirms that same-cycle external AR plus a matching response
is classified as owned and does not spuriously fault. The new completion gate
does not feed back into router AR/R readiness, so it does not create a loop or
withdraw a bus commitment. An unknown response concurrent with descriptor valid
now prevents the descriptor handshake; one concurrent with completion has error
priority. The targeted wrapper test is required in addition to standalone router
and full numerical workload regressions, because the standard memory adapter
never generates an unknown RID.

The targeted `run_shared_fault_gate.sh` fixture uses the real shared wrapper and
router with a clearly named **control-only core stub**. The stub forces inner
completion and counts accepted descriptors. Tests cover all four unexpected or
unissued IDs, checking combinational suppression before the edge, no descriptor
acceptance on the faulting edge, sticky publication blocking afterward, normal
control behavior and reset recovery. This directly tests wrapper priority; it
does not claim real arithmetic/AXI memory task fault execution. The separate full
attention run uses the real core. The router test also checks `fault_now` against
its independently tracked issued-response ownership on every observed cycle.

## Memory-model clock-edge correction

The first full regression after adding combinational fault priority exposed a
testbench scheduling defect: its C++ model cleared the pending flag when a last
R beat handshook, but left the RTL-facing RVALID asserted until the next call to
`step()`. After the rising edge freed the RID, a caller inspecting combinational
`protocol_error` therefore saw that retired beat as an unsolicited new response
and prematurely exited the later B-error fixture before any output write.

The fixture now updates Q/K RVALID, V RVALID and BVALID from their pending flags
**after** the accepting rising edge and reevaluates before returning. A stalled
beat keeps its pending flag and unchanged payload. This preserves the accepted
handshake and correct source behavior; hardware fault detection is not masked
or relaxed. Fresh integrated and autonomous runs are needed after this test-only
change, with failed-run artifacts retained as diagnostic evidence.
