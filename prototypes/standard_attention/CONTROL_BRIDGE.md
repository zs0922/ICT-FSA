# Isolated full-AXI32 to AXI-Lite32 control bridge

`attention_control_bridge.sv` adapts a defined subset of full AXI to the existing 32-bit AXI-Lite register endpoint. It is a prototype transport block, not a production diplomacy node or a deployed NM37 address map. Its first use is independent transport testing and a wrapper around the real `attention_mmio` register logic; that register test is not an arithmetic or board result.

## Interface

The upstream `s_*` interface has 64-bit AW/AR addresses, 4-bit AW/AR/B/R IDs, 8-bit AWLEN/ARLEN, 3-bit SIZE, 2-bit BURST, one-bit LOCK, 32-bit W/R data, 4-bit WSTRB and ordinary VALID/READY, WLAST and RLAST signals. The downstream `m_*` AXI-Lite interface uses eight-bit page offsets and 32-bit data, with independent AW/W and B, AR/R channels. Inputs are `clk` and synchronous `reset`.

PROT/CACHE/QOS/REGION/USER are not represented. A future production adapter must explicitly document/tie those sidebands and validate the actual negotiated widths; this subset wrapper is not proof that arbitrary full AXI masters are supported.

`PAGE_BASE` is a 64-bit elaboration parameter, default `0x9000`. It selects one 256-byte page and must be 256-byte aligned; a misaligned parameter rejects all requests. A request's full `[63:8]` address must match the selected page before its low eight bits can be forwarded. This prevents high-address aliases. The default is a proposed isolated-test mapping, not a currently allocated production register page.

Supported accesses are exactly:

- LEN=0, SIZE=2 (one 32-bit beat), word-aligned address;
- BURST=FIXED (0) or INCR (1), LOCK=0;
- writes have WLAST=1; any WSTRB is carried unchanged, with register-specific strobe rules enforced by the downstream endpoint.

Each direction allows one outstanding transaction. Read and write directions operate independently. IDs are retained until their response handshakes. The Lite endpoint does not receive IDs.

## Writes: validate before any register side effect

AW and W each have one independent input buffer, so W-before-AW is supported. Neither Lite AW nor Lite W is asserted until both the full AW and its required single W have arrived and all supported-access/framing checks pass. A partially accepted or invalid upstream request cannot commit only one side of a Lite command.

For a legal request, the bridge holds each downstream AW/W VALID and payload until that channel handshakes; either ordering and independent stalls are supported. It then captures the Lite B response and holds upstream BID/BRESP/BVALID stable under backpressure. A response stall cannot repeat the write. Downstream errors are forwarded rather than converted to OKAY.

Unsupported AW requests never reach Lite. They consume exactly `AWLEN+1` upstream W beats and return one SLVERR (`2'b10`) with the captured AWID. The drain counter is nine bits, including LEN=255 / 256 beats. The bridge cannot finish a declared burst if the producer stops supplying required beats; there is no watchdog or fabricated completion.

**Malformed WLAST is a sticky write-framing fault.** On every buffered W beat, compare WLAST with the declared final-beat position. Early or missing/late WLAST sets the fault. Continue draining the current declared `AWLEN+1` beats without waiting for an arbitrary later WLAST, then return SLVERR. After its B response, new AW and W remain blocked until coordinated reset. Read traffic remains available. This prevents extra late W data being paired silently with a later AW. A legal LEN=0 request with WLAST=0 therefore consumes one beat, returns SLVERR and closes subsequent write ingress.

An unsupported address/size/burst/lock with otherwise correct framing does not latch the framing fault and may be followed by another transaction after its B handshake. Extra W beats beyond the declared count are never guessed away or used to reconstruct a broken stream; recover the producer and coordinate reset when framing has failed.

## Reads: preserve declared response framing

A supported AR is held on the Lite side until accepted. The single Lite response is captured and returned with the original RID and RLAST=1, preserving RDATA/RRESP and holding them under backpressure.

An unsupported AR does not reach Lite. It returns exactly `ARLEN+1` zero-data SLVERR beats, all with the original RID, and RLAST only on the final beat. Each counter step occurs on an actual upstream R handshake, so stalled responses cannot lose or duplicate beats. LEN=255 produces 256 error beats. A subsequent AR is accepted only after the prior final response handshake.

## Reset and integration limits

Reset clears buffered addresses/data, response state, counters and the sticky framing fault. It is not a transaction cancellation service. Use it only with quiescent interfaces or coordinated reset of upstream, bridge and downstream; otherwise a delayed old response or write beat could belong to a discarded transaction.

This block adds no FPGA programming, PE changes, physical-memory protection, causal semantics, model execution or clock-domain crossing. Those remain separate layers. For a future NM37 wrapper, preserve the existing XDMA clock converter and test the actual fragmenter/buffer/diplomacy path in addition to this isolated bridge.

## Reproduction

The independent test runner is:

```bash
bash prototypes/standard_attention/run_attention_control_bridge.sh
```

Use its printed fresh evidence directory and final source-hash verification as the test record. The bridge source is also warning-clean under:

```bash
verilator --lint-only -Wall prototypes/standard_attention/attention_control_bridge.sv
```

Full acceptance requires the independent randomized transport test and root rerun, plus a separate integration test against the real MMIO register block. A lint pass alone is not functional acceptance.

## Connected real-attention test

`axi_control_attention.sv` connects this bridge to the existing guarded real
attention core. The test submits 26-word descriptors at `0x9000 + offset`, uses
rotating four-bit IDs, polls full-address STATUS/ID and ACK, and checks actual
memory output. High-address and neighboring-page START aliases must not launch
work. The wrapper gates control ingress until its automatic startup completes.

With the cached full-core environment from [MMIO_RUNTIME.md](MMIO_RUNTIME.md):

```bash
bash prototypes/standard_attention/run_axi_control_attention.sh
# Replace RUN with the fresh Results directory printed by the runner.
RUN=/tmp/fsa-axi-control-attention.REPLACE
"$FSA_CONST_PYTHON" examples/standard_attention/verify_mmio_attention.py "$RUN"
"$FSA_CONST_PYTHON" examples/standard_attention/verify_attention_readback.py "$RUN"
```

The framing-fault state belongs to the bridge: software must handle the AXI
error response and cannot assume SA01 STATUS reports that transport error.
The public `busy` is not a control-transaction quiescence indicator. Coordinated
reset must account for buffered/outstanding control AW/W/B/AR/R as well as memory.
No NM37 diplomacy connection, actual BAR allocation, CDC or timing pass follows
from this simulated wrapper. See the [acceptance record](../../docs/standard-attention/control-bridge-review.md).
