# Standard attention production integration audit

Audit baseline: `db992186`. The integration routes below are proposals, **not production-wired, synthesized or board validated**. At this baseline the controller-attention prototype accepted V through a direct FP32 stream. The subsequent [memory prototype](../../prototypes/standard_attention/MEMORY_CONTROLLER_ATTENTION.md) implements an isolated reader and AXI-memory simulation; a production descriptor endpoint, board AXI connection and output DMA remain missing. Preserve legacy default elaboration and register/ISA behavior. Evidence below references repository-relative source lines at this checkpoint.

## Actual NM37 memory path

| Fact | Source evidence |
|---|---|
| NM37 selects 16×16 and one FSA memory port | `fpga/src/main/scala/nm37/Configs.scala:30–33` |
| HBM, FSA DMA and host XDMA share one AXI crossbar and HBM AXI_00 | `fpga/src/main/scala/nm37/TestHarness.scala:65–94` |
| Negotiated FSA/HBM data bus is **256 bits / 32 bytes**, not the prototype's 512-bit vector | `fpga/src/main/scala/u280/AXIHBM.scala:78–88`; `generators/fsa/src/main/scala/fsa/AXI4FSA.scala:184–185` |
| HBM advertises full-width transfers 32..512 bytes | `AXIHBM.scala:85–86` |
| FSA data clock is DUT clock; APB is separate management clock | `TestHarness.scala:83–87` |
| DMA local read ID0, instruction fetch local ID1; RR arbitration followed by two-entry registered queue | `generators/fsa/src/main/scala/fsa/dma/DMA.scala:67–79`; `AXI4FSA.scala:109–123` |
| Current master ID range is `[0,2)` when fetch enabled, otherwise `[0,1)` | `DMA.scala:141–144` |
| All non-ID1 responses currently go to legacy LoadQueue, which asserts ID0 | `DMA.scala:74–79`; `dma/LSQ.scala:234–245` |

The master-local IDs above are **not the external HBM wire ID values**: AXI4Xbar remaps masters' IDs. The HBM bundle width is negotiated (`AXIHBM.scala:20–25,103–115`); do not hardcode a guessed physical ID width in the new reader. Extending local IDs requires an elaboration check through the xbar and HBM wrapper.

The advertised address aperture is 0..0x3ffffffff (34 address bits), while the IP configuration is one 8GB stack (`AXIHBM.scala:60–61,81`). This aperture is not proof all 16GiB are usable. Enforce the configured/allocated device-memory region and actual supported capacity, plus arithmetic overflow checks; do not use the aperture alone as an allocation limit.

## Why legacy scratchpad cannot directly supply FP32 V

Production `FSA.scala:76–81,92–109` instantiates scratchpad with `ev.elemType.getWidth` (FP16 in this profile) and accumulator SRAM with `ev.accType.getWidth` (FP32). Scratchpad row = 16×16 bits = 32 bytes. New PV expects one feature's **16 key values ×32 bits =64 bytes**.

Legacy DMA load is hardwired to scratchpad narrow writes; it simply reinterprets incoming bus bits as scratchpad elements (`dma/LSQ.scala:236–239`). Uploading FP32 bytes through that port would turn each FP32 value into two unrelated FP16 elements; it does not preserve the new PV contract. Storing raw halves across two rows could preserve bytes only with a new gather/reinterpret port and explicit addressing—not by reusing the old PE interpretation.

The existing FP32 accumulator does not solve V loading: it has DMA narrow **read** ports but zero narrow write ports (`FSA.scala:103–109`), and the DMA interface only exposes spadWrite/accRead (`dma/DMA.scala:25–33`). Although `DMAInstructionSRAM.isAccum` exists (`isa/DMAInstruction.scala:13–17`), DMA request construction does not route loads using it (`dma/DMA.scala:38–52`). Do not assume the field enables load-to-accumulator.

## Minimal first integration contract

1. **Optional feature gate, default off.** Add a separate standard-attention control/descriptor endpoint with an explicit capability/version ID. Keep existing MMIO offsets and three-word matrix/four-word DMA ISA unchanged. Decoder currently only routes MATRIX/DMA/FENCE (`frontend/Decoder.scala:35–68`); do not silently reinterpret legacy instruction words.
2. **Mutually exclusive job ownership initially.** Accept new descriptor only when legacy decoder queues, DMA/fetch outstanding transactions and core are drained. Lock the job's descriptor at acceptance; reject starts/descriptor writes while active or keep writes in a separate shadow bank. No concurrent legacy matrix job. Internal job ownership must prevent conflicting scratchpad/control accesses. The host allocator must retain exclusive ownership of Q/K/V/output/instruction ranges until completion; preventing independent XDMA writes in hardware would additionally require an explicit address-range guard and is not provided by a busy bit. This avoids internal sharing before adding performance overlap.
3. **First V reader: one outstanding full-width burst.** A distinct reader issues 256-bit AXI INCR bursts, checks length/RLAST/RRESP and address alignment/range/4KiB boundaries, reserves receive capacity before AR, then assembles **two beats into one 512-bit V feature vector**. Low-address beat maps keys0..7, second keys8..15; define little-endian FP32 bytes explicitly. The output vector/index must remain stable on backpressure. Consume neither half twice and never expose half a feature. Finite/normal/zero checks remain in PV.
4. **Proposed V storage layout:** `V[tile][feature][key_lane]`, FP32, with byte offset `tile * value_dim * 64 + feature * 64 + key_lane * 4`. This is an explicitly packed/transposed layout; it is not ordinary row-major `[seq, d]`. Pad the final key tile with +0. For the first implementation require contiguous 64-byte features and a 32-byte-aligned base. d16/d64/d128 tiles occupy1024/4096/8192 bytes. Burst splitting is still needed at 4KiB pages. Host packing belongs in end-to-end timing.
5. **Transport integration choices:** preferred first low-impact variant is an optional separate AXI master on the existing NM37 xbar, leaving legacy DMA's internal ID0/ID1 demux unchanged; diplomacy allocates IDs across masters. If sharing the DMA node instead, add explicit local ID2, enlarge `IdRange`, change the AR arbiter to three requesters, demultiplex 0/1/2 explicitly, and fault on unknown IDs. The current `!isFetch` branch would incorrectly deliver ID2 to legacy SRAM. Neither route creates an additional HBM port or guarantees bandwidth.
6. **Descriptor minimum:** version/type, Q/K layout/base, packed V base, output base, query/key lengths, query absolute offset, head dimension, value dimension, causal flag, supported scale policy, job ID and bounded allocation spans. Validate all dimensions/layouts, padding, lengths, alignments, address overflow and overlap before issuing memory traffic. First transport-only milestone can expose a tile descriptor `(V address, value_dim)` to the already controlled tile harness; this is not a complete attention frontend.
7. **Output and completion are separate necessary work.** New normalized FP32 vectors cannot be written back merely because legacy StoreQueue exists: it reads legacy accumulator SRAM (`dma/LSQ.scala:142–158`). Add a bounded output buffer/write master or a deliberate accumulator-write bridge. A job completes only after final normalized vector and all write responses succeed. Internal online/PV history commits and `tile_done` on a nonfinal tile are insufficient. Any fault invalidates the complete output tensor, even if partial writes occurred.

## Arbitration and correctness traps

- Q/K DMA, instruction fetch, V reads, output writes and host uploads all contend for AXI_00. Added IDs permit distinct response ownership, not extra bandwidth. RR grant per burst does not bound total completion time under slow consumer backpressure; bound burst lengths and reserve buffers before requests.
- IFETCH is single-outstanding with a full-burst reserved FIFO, 16-beat limit and explicit 4KiB split (`frontend/InstructionFetch.scala:6–14,40–77`). Its 32-bit instruction serializer (`:79–86`) is not a V-vector reader. Reuse the verified flow-control ideas, not its instruction protocol.
- AW/W ownership and B-response routing must be implemented for any shared output writer; read-side ID changes alone are insufficient.
- Reset while AXI transactions are outstanding cannot merely clear a local FIFO and recycle IDs; either coordinated fabric reset or a defined drain/abort protocol must prevent late responses entering a new job. Keep the existing mesh reset-plus-flush rule distinct from memory-response draining.
- Existing fence expression uses `outFence.bits.dma` for both DMA and matrix waits (`AXI4FSA.scala:204–205`). This is an audit observation, not a fix or proof of a failing current workload. New completion must explicitly wait for its own memory/core state; audit the intended fence bit semantics separately before reusing this signal.

## Minimum validation before production edits/board claims

A. Standalone V reader with 256-bit AXI behavioral slave: d16/64/128, exact half-beat packing, page boundaries, tails/padding, random AR/R/output stalls, RRESP faults, short/long RLAST, repeated jobs and abort/reset. Verify actual received bytes independently against packed host data.

B. Connect reader to the existing real-controller attention harness, replacing direct V injection. Check unchanged FP32/FP64 attention references, final-output backpressure and fault isolation. Preserve metadata that V now comes from AXI simulation rather than claiming HBM board use.

C. Elaborate optional feature through real NM37 diplomacy with legacy feature-off equivalence checks and feature-on ID/width assertions. Simulate legacy DMA/fetch plus new reader contention, verify no response misrouting, and test output write acknowledgements/completion when that path is added.

D. Only after descriptor frontend, output writeback, real FSA embedding, and all regression gates pass: complete synthesis/place-and-route/CDC/reset review and emit a distinct experimental bitstream. No 150MHz performance/resource claim follows from prototype simulation.
