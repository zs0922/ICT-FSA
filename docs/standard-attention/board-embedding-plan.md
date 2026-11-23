# NM37 standard-attention board embedding plan

Historical proposal (superseded where noted below). Source inspection checkpoint: `66768447`. This is a proposed integration, not an implemented NM37 configuration, synthesized design, timing result or bitstream. Current full-core and MMIO evidence is simulation evidence. Keep existing production sources, profile behavior and old build directories intact.

## Implemented source-integration update

The [NM37 integration review](nm37-integration-review.md) records the implemented `StandardAttentionNM37Config`, packaged `axi_control_attention` BlackBox, and elaborated single-array wiring. The proposal below is retained as design rationale, not current implementation status. In particular, the control node now advertises the full 32-bit address range to preserve XDMA address width; the bridge rejects addresses outside 0x9000–0x90ff. Physical implementation and full interconnect runtime acceptance remain pending.

## Recommended first board configuration: compile-time replacement

Add an explicit, default-off `StandardAttentionModeKey` (proposed name), with a new experimental NM37 configuration selecting it. The NM37 harness must instantiate **either** the current `AXI4FSA` **or** a new `AXI4StandardAttention` LazyModule, never both in this first configuration.

The reason is structural, not just job ownership: [`GenerateControllerScore.scala`](../../prototypes/standard_attention/GenerateControllerScore.scala) constructs `ControllerScoreParts` with its own `MatrixEngineController`, 512-row banked scratchpad, `InputDelayer` and 16×16 `SystolicArray`. The standard-attention prototype already contains a physical PE array. Connecting that black box alongside `AXI4FSA` (which constructs `FSA`, which constructs another array) would duplicate the array. A software mutex would not remove that hardware. A later dual-ABI design sharing one physical array requires a deliberate refactor of ownership, storage and control ports; it is not this first board integration.

The legacy branch remains the default, including its 0x8000 register page and instruction-fetch/DMA behavior. The new standard configuration has a distinct register interface and host runtime. It must not claim compatibility with the old `F.FPGA` instruction protocol. Old host software must fail capability discovery instead of silently submitting to a different ABI.

## Current board connections and proposed edit points

| Repository file | Observed current role | Proposed change, not yet implemented |
|---|---|---|
| [`fpga/src/main/scala/nm37/TestHarness.scala`](../../fpga/src/main/scala/nm37/TestHarness.scala) | Instantiates `AXI4FSA` inside `dutDomain`, shares HBM AXI_00 through `AXI4Xbar` with XDMA; directly connects XDMA AXI-Lite to FSA config node | Compile-time selection of exactly one accelerator; connect selected memory node to the existing xbar and selected control node to the existing Lite bridge |
| [`fpga/src/main/scala/nm37/Configs.scala`](../../fpga/src/main/scala/nm37/Configs.scala) | Selects 16×16 FSA, one memory port and DUT clock policy | Add a named standard-attention experimental config; preserve `EmptyNM37Config` behavior |
| Proposed `generators/fsa/src/main/scala/fsa/AXI4StandardAttention.scala` | Does not exist | Diplomacy master/slave nodes, black-box boundary, full-AXI sidebands/IDs, address checks and startup sequencer |
| Proposed `generators/fsa/src/main/scala/fsa/StandardAttentionBlackBox.scala` | Does not exist | Scalar-port black box for generated `mmio_shared_attention`, with a reproducible RTL resource/file manifest |
| [`generators/fsa/src/main/scala/fsa/AXI4FSA.scala`](../../generators/fsa/src/main/scala/fsa/AXI4FSA.scala) | Legacy register map, queues, decoder, semaphores, instruction fetch and FSA instance | Leave unchanged for the first mutually exclusive profile |
| [`generators/fsa/src/main/scala/fsa/dma/DMA.scala`](../../generators/fsa/src/main/scala/fsa/dma/DMA.scala) | Local ID0 for DMA, ID1 for optional instruction fetch; all non-fetch read responses go to legacy load path | Leave unchanged; do not route new standard-attention responses into this demultiplexer |
| [`fpga/src/main/scala/u280/AXIHBM.scala`](../../fpga/src/main/scala/u280/AXIHBM.scala) | 256-bit slave, transfers 32..512 bytes, startup gate, APB/AXI clock/reset management | Reuse existing memory endpoint/startup behavior; verify newly negotiated widths, do not alter APB clock policy |
| [`fpga/src/main/scala/u280/CustomOverlays.scala`](../../fpga/src/main/scala/u280/CustomOverlays.scala) | Existing XDMA full/Lite clock converters bring traffic into DUT domain | Reuse these CDC boundaries; do not wire PCIe clock-domain signals directly into the attention core |

A150/APB100 supplies the intended board clock topology, not a timing guarantee for the new arithmetic/storage/control design. The new profile must undergo its own implementation and timing acceptance.

## Control page and AXI-Lite adaptation

Propose `AddressSet(0x9000, 0xff)` for the new 256-byte page. This is a **proposed allocation**, not a currently implemented or externally reserved address. Check the complete elaborated address map before adopting it. The existing legacy page is `AddressSet(0x8000, 0xff)`; do not alias it to the new interface. In standard mode the unused legacy page should produce the fabric's defined unsupported-address behavior, or an explicit error responder if needed for safe host probing.

Use an `AXI4SlaveNode` with 4-byte beat width and a deliberately restricted single-word access contract, plus an adapter to the existing [`attention_mmio.sv`](../../prototypes/standard_attention/attention_mmio.sv). `AXI4RegisterNode` is not a drop-in connection to this already implemented AXI-Lite slave: bypassing its transport would duplicate register semantics and lose tested SLVERR behavior. Retain the harness's AXI buffer/fragmenter as appropriate, and test their actual negotiated behavior.

Required adapter responsibilities:

- Decode the whole page before passing the low eight address bits; low-bit truncation alone must not alias unrelated addresses.
- Preserve independent AW and W arrival, WSTRB, and B backpressure. Capture incoming AWID until its corresponding response, and capture ARID until R response; the SV Lite endpoint does not carry IDs.
- Enforce/support the negotiated AXI request sizes, lengths and WLAST. Single 32-bit word transfers are the first supported contract. Unsupported requests must receive an error without partially committing a command. Do not silently ignore LEN/SIZE or a malformed WLAST. If the fragmenter transforms larger requests, test that transformation and error propagation explicitly.
- Keep read data/response/ID stable under R backpressure and write response/ID stable under B backpressure. No interrupt is required initially; polling is sufficient.
- Do not add a soft reset register: clearing local state cannot cancel issued memory traffic.

The implemented local register page is:

| Offset | Meaning |
|---|---|
| 0x00 | Capability `0x53413031` (`SA01`), not a bitstream identity |
| 0x04 | Interface version 1 |
| 0x08 | Status: bit0 busy (pending/active/core busy), bit1 pending, bit2 done, bit3 error |
| 0x0c | Write exact 1 = START, exact 2 = ACK, full WSTRB required; read returns 0 |
| 0x10 / 0x14 | Submitted / completed job ID |
| 0x18 | Sticky error code: 1 core fault, 2 unexpected completion, 3 wrong completion job ID |
| 0x80..0xe4 | 26 descriptor shadow words; remaining page holes are unsupported |

Descriptor words: 0 head dimension, 1 value dimension, 2 flags (`fresh`, `last`, `causal` in bits0..2), 3 query base, 4 query end, 5 key base, 6 KV length, 7/8 QK address, 9/10 V address, 11/12 output address, 13/14 allocation aperture base, 15/16 exclusive aperture limit, 17/18 Q identity, 19 job ID, 20 context ID, 21..25 reserved zero. All 64-bit fields use low word first. START snapshots the complete descriptor; pending/active/unacknowledged completion/fault rejects descriptor writes and new START. ACK clears a successful completion only, not faults.

One descriptor still represents one Q/KV tile operation. Software must traverse query blocks, heads and layers and issue successive KV descriptors, retaining matching context identity. The hardware is not yet a whole-model loop engine.

## Shared AXI memory node and explicit ID handling

Create a new `AXI4MasterNode` for the standard core with a local read ID allocation covering `[0,2)`: QK=0, V=1. Current [`attention_shared_read.sv`](../../prototypes/standard_attention/attention_shared_read.sv) exposes a two-bit ID field so it can detect values 2/3 in standalone fault tests, but legal local IDs remain 0/1. A diplomacy port may negotiate only one local ID bit. Explicitly assert the outgoing high bit is zero and zero-extend a one-bit incoming local RID to the prototype; never silently discard unexpected nonzero high bits on a wider interface.

Connect this master to the existing HBM xbar **instead of** legacy `fsa.memNode` in standard mode. XDMA remains another master so host upload/download continues. The local ID numbers do not conflict merely because the legacy DMA used the same numbers: masters have separate ranges and the xbar remaps them. Nevertheless, actual HBM-facing ID width and mapping must come from elaboration, not a guessed literal. `CustomXDMAParams` defaults to four ID bits; neither that default nor the prototype's two-bit port establishes the final merged bus width. Archive the negotiated master/slave widths and inspect the generated HBM IP interface for compatibility.

The adapter must drive valid full-AXI sidebands (cache/prot/qos/lock/user defaults appropriate to uncached device memory) and check the 256-bit data/32-byte transfer contract. Reader bursts are INCR, at most 16 beats, and do not cross 4KiB boundaries. The HBM slave currently advertises precisely 32..512-byte transfers, so no data width conversion is expected.

The output writer has one outstanding write burst and no BID port in the current prototype. Assign a defined local AWID (0 is sufficient), then **check the returned BID** before delivering its B response. A wrong/unsolicited BID must not be converted into a successful response for that writer. Isolate it, latch a bus fault, prevent false completion, and drain already committed valid transactions. This requires an explicit aggregate adapter-fault path into the MMIO/core completion logic; the current top has no such external-fault input. Add and verify it before board connection. The shared read router's existing same-cycle `fault_now` treatment is the model for completion/error priority, not permission to truncate BID or RID.

AR/AW/W that have been asserted cannot be withdrawn because of an aggregate fault. Existing response routing/drain contracts must remain intact. A fault can leave a destination partly written; discard the whole job's output.

## Physical address limit is a hardware integration blocker

The current descriptor/core ports use 64-bit addresses. HBM's diplomacy aperture is `0..0x3ffffffff` (34 bits), while the IP is configured as a single 8GB stack. The full advertised 16GiB aperture is not evidence of 16GiB capacity.

The prototype checks arithmetic overflow and a **caller-provided** allocation aperture. That is not sufficient before adapting to a narrower physical bus: a caller could supply a high aperture, pass all prototype checks, and then have its address truncated into unrelated low memory. Add a fixed hardware physical-region check before *any* QK/V/output request, then retain the narrower allocated-span checks. Require all relevant exclusive ends to fit both limits. An assertion on already emitted addresses is useful but does not replace side-effect-free descriptor rejection.

For the first board tests, select a conservative region whose allocation and accessibility have actually been verified (the existing host configuration may use a smaller region such as 256MiB); record its exact base/limit in the generated standard-attention configuration. Do not assume the whole advertised aperture is safe. Host allocations must retain Q/K/V/output ownership until completion; a busy bit does not prevent independent XDMA writes into those ranges.

## Reset, startup and the 96-cycle flush

The mesh contains unreset pipeline links. Accepted prototype tests require core reset followed by **96 invalid flush clocks**. The board wrapper must generate these cycles automatically in the DUT clock domain; requiring users to manually write an initialization command would permit unsafe early jobs.

Proposed startup sequence:

1. Assert reset coherently with the existing DUT/fabric reset. Clear MMIO, core and adapter outstanding state together only under the existing coordinated reset contract.
2. Deassert core reset, keep `flush=1`, and count 96 full DUT rising edges. Keep incoming control AW/W/AR acceptance closed until initialization ends, so no START can race startup; no descriptor or SRAM command should issue during flush.
3. Deassert flush and open control acceptance. Test the first/last counter edge explicitly. Flush is startup-only, not a runtime pause or cancellation mechanism.
4. Existing HBM startup gating may still hold memory requests while calibration completes. Preserve request VALID/payload during that wait. The APB100 startup and PCIe/DUT clock converters remain unchanged.
5. On runtime loss of lock, PCIe reset or an unrecoverable fault, require the coordinated recovery policy. Do not locally reset the core while unrelated fabric responses can arrive. Host state/memory ownership must be reinitialized when the existing board reset invalidates them.

Current NM37 `HBMPLLResetControl`, `ResetWrangler`, `HBMStartupControl` and `HBMAXIStartupGate` already manage board startup and coupled reset conditions. The new wrapper must integrate with those signals, not invent an independent unsynchronized reset. Re-run CDC/reset review after integration, including both AXI-Lite and memory paths.

## Packaging the generated core without duplicating it

The currently tested `mmio_shared_attention` scalar boundary is suitable for a black box, but the prototype runner is not yet a production packaging flow.

- Generate arithmetic/PE/controller modules from the current Scala sources and fixed constant generation policy, with recorded tool versions and source hashes.
- Include the real SV wrapper dependency graph (MMIO, shared router, autonomous scheduler, memory reader/writer wrappers, score capture/finalize, online softmax, PV and normalization) plus generated arithmetic. Production resources must be reproducible from the selected commit, not copied from an arbitrary `/tmp` diagnostic directory.
- `GenerateAutonomousAttention` emits an `AutonomousAttentionParts` structural carrier. That carrier is used to obtain the child module definitions. **Instantiate only `mmio_shared_attention` at the production black-box boundary**, not that carrier as a second live core. Uninstantiated definitions in a file are not duplicate hardware; instantiating both tops is.
- Freeze a deterministic manifest of generated/handwritten RTL, hashes and source/tool provenance. Avoid duplicate definitions and uncontrolled wildcards; verify the actual synthesis top and one-array instance count.
- Add a production packaging step and artifact checks before `elaborate`/`implement`, with clear missing-resource diagnostics. Keep old profiles independent of these resources when the new mode is off.

Storage differs from old FSA: the prototype scratchpad has 512 rows, and V/PV/normalizer/output buffering uses FP32 data and large memories. The old A150 resource numbers cannot be reused for this design. Check RAM inference, LUTRAM/BRAM use and timing after synthesis, rather than predicting them from the preserved 16×16 PE size.

## Validation and delivery sequence

1. Finish current actual-core MMIO runtime simulation: host-style START/ACK, actual QK/V memory and output readback, consecutive query blocks/KV tiles, numerical checks, bus stalls and injected faults. A register stub alone is not this gate.
2. Implement and independently test the board adapter: page decode, AXI IDs/sidebands, independent AW/W, unsupported transfer rejection, physical aperture checks, BID/RID faults and same-cycle fault/completion priority. Test the 96-cycle startup boundary and reset during quiescent versus coordinated in-flight cases.
3. Elaborate legacy mode and verify the old design remains unchanged apart from expected build metadata. Elaborate standard mode and assert one PE array, data width 256, legal local/merged IDs, address map, clock domains and correct resource manifest. Inspect instance hierarchy for accidental carrier/core duplication.
4. Simulate standard master plus XDMA traffic through the actual diplomacy bridge/xbar, including contention, backpressure, reordered read responses across IDs, output B faults, HBM startup stalls and controlled reset. Verify no legacy load-queue path receives standard responses.
5. Run synthesis and full place-and-route for the new profile, inspect routed timing/constraints/CDC/reset findings and resources. 150MHz is a target. Export a distinctly identified experimental bitstream only after acceptance; do not overwrite legacy artifacts or automatically program a board.
6. After the user confirms the actual programmed bitstream and BDF/XDMA mapping, run capability/config checks, single-tile then multi-tile d16/d64/d128 and causal attention tests. Record build/bit/config hashes, exact input seeds, errors, AXI/compute counters and host stage timings.
7. Add the real device-memory and MMIO transport to the tested Python runtime, with explicit upload completion before START, readback after verified completion, allocation retention, timeout poisoning and no hidden software fallback. Then restore the small-model experiment and progress to supported real-model attention calls.

For performance, retain host packing/upload/MMIO/wait/readback/reference times separately and add new hardware counters whose counting windows are documented. Legacy `mxBubble` described the old instruction path; it is not automatically the new descriptor engine's bubble metric. A numerical simulation pass or an unchanged PE pipeline is not a throughput result or a 150MHz timing pass.

## Guarded prototype progress

The follow-on guarded-MMIO checkpoint implements physical descriptor admission,
automatic 96-cycle flush and local BID checking in an isolated real-core wrapper.
See [acceptance](board-guard-review.md). This addresses the prototype protection
logic described above, but does not implement the proposed diplomacy nodes,
full-page AXI decode, physical-width adaptation, board startup/CDC connection or
experimental NM37 profile. The plan's production and physical gates remain open.

The following control-bridge checkpoint implements the fixed-width isolated
AXI32-subset page adapter and tests it around real arithmetic; see
[control-bridge-review.md](control-bridge-review.md). Its 64-bit address and
4-bit ID are explicit prototype port widths, not evidence of negotiated production
widths. The production diplomacy binding and full-system regression remain open.
