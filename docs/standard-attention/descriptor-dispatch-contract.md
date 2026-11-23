# Descriptor and autonomous slice dispatch contract

Status: proposed integration contract, audited against checkpoint `37663d73`. This document does not claim that a production descriptor frontend, MMIO ABI, Q/K DMA connection, or board integration exists. The current checkpoint still preloads Q/K through a testbench SRAM port and issues commands from C++. The new standalone Q/K fetch component is a prerequisite, not an implementation of this whole contract.

## One descriptor, one KV tile

One descriptor processes up to 16 query positions against one 16-key tile; an attention query block spans sequential descriptors. Keep a single active context initially. Latch the entire descriptor on its valid/ready handshake; changes on the caller's live pins must have no effect afterward.

| Field | Contract |
|---|---|
| `job_id`, `context_id` | Proposed software-visible identifiers, echoed in completion/error records; not present in the current compute wrappers. A context identifies one batch/head/query block, not merely equal dimensions. |
| `query_base`, `query_end` | Absolute query indices, unsigned 32 bits, with `query_base <= query_end`; query lanes beyond the exclusive end are masked. Current RTL permits a query end beyond this block; the block still contains only 16 lanes. |
| `key_base`, `kv_length` | Absolute tile start and exclusive KV end. Fresh starts at key 0; subsequent starts advance exactly 16. Empty KV uses one masked tile at key 0. |
| `head_dim` | Q/K feature dimension: exactly 16, 64, or 128; slice count is `head_dim / 16`. |
| `value_dim` | V/output feature dimension: independently 16, 64, or 128. |
| `fresh`, `last_tile` | Fresh discards old online history; `last_tile == (wide(key_base) + 16 >= kv_length)`. Nonempty KV requires `key_base < kv_length`. |
| `causal` | Absolute-position mask `key_position <= query_position`, combined with query and KV bounds. No arbitrary/additive mask in this ABI. |
| Q/K packed address + allocation span | One complete packed tile, `64 * head_dim` bytes, described below; 32-byte aligned. Proposed frontend must validate the whole span before any read. |
| V packed address + allocation span | Feature-major `[value_dim][16 keys]` FP32, `64 * value_dim` bytes, 32-byte aligned. |
| output address + allocation span | Feature-major `[value_dim][16 query lanes]` FP32, same byte count/alignment; only required/written on the last KV tile. |
| scale | Fixed `1/sqrt(head_dim)`, applied once after all Q/K slices. No caller-supplied scaling in the first ABI. Constants currently are FP32 `0x3e800000`, `0x3e000000`, `0x3db504f3`. |

Validate additions with an extra carry bit, including position and inclusive last-byte address calculations. Current finalizer rejects query/key bases above `0xfffffff0`; preserve that policy until wider position support is independently verified. A 64-bit interface is not proof of physical address reachability: allocated ranges, advertised address width, actual HBM capacity and ownership must all be checked before dispatch. Reject overlapping output/input spans in the first implementation. Hold input allocations immutable and output allocations exclusively owned until final completion or error drainage; the host/XDMA can otherwise change memory without compute seeing it.

## Q/K packed layout and SRAM preload

For slice `s`, row `j`, feature lane `r`, all in 0..15:

```
SRAM[s*32 + j][r]      = Q[15-j][s*16+r]
SRAM[s*32 + 16 + j][r] = K[j][s*16+r]
```

Each SRAM row is one AXI256 beat: sixteen little-endian FP16 words, lane 0 in bits 15:0. The packed buffer is in ascending SRAM row order, interleaving the Q block and K block per slice. Size is 32 rows/slice * 32 bytes/row. The largest supported tile occupies rows 0..255 of the existing 512-row scratchpad. Host padding must fill inactive Q/K rows with +0, including the empty-KV tile. Masking does not justify arbitrary NaN/Inf payloads in padded lanes.

The current wrappers expose `write_ready` only when compute is idle. Therefore preload **all slices before compute `begin`**. Beginning computation and then attempting to fill scratchpad deadlocks or violates ownership. The dispatcher owns scratchpad during preload and throughout compute; neither the legacy DMA nor another caller may overwrite it. Initially do not overlap Q/K load with active computation, even when an address appears unused.

## Dispatch state machine

1. `IDLE`: accept and latch one descriptor only when there is no active task or fault and bus state is quiescent.
2. `VALIDATE`: check every address, dimension, mask boundary, fresh/last relation, context continuation and supported mode. **Invalid descriptors issue no Q/K AR, V AR, SRAM writes, AW or W.** Existing inner guards are defense in depth; they are too late to protect a preceding Q/K DMA unless these checks are also performed here.
3. `PRELOAD`: launch Q/K fetch, drain AXI responses and accept its SRAM writes. Wait for successful final SRAM write, not merely last R handshake. On any error do not begin compute; drain any outstanding bus transaction before reset.
4. `BEGIN`: handshake the latched descriptor with `writeback_controller_attention`. Its staged V reader/writer startup is retained. No controller commands before that handshake.
5. For each slice `s` in ascending order, perform three distinct handshakes:
   - `LOAD_STATIONARY`: hold `cmd_valid=1, cmd_dot=0, cmd_addr=32*s` until `cmd_ready`.
   - `RESERVE`: hold `reserve_valid=1` until `reserve_ready`; exactly one credit for this slice.
   - `DOT`: hold `cmd_valid=1, cmd_dot=1, cmd_addr=32*s+16` until `cmd_ready`.
6. Advance to the next slice's LOAD only after the prior DOT handshake; readiness gates must still be obeyed. `controller_score_capture` blocks commands while `wave_pending`, even after the controller becomes idle. A reservation grants capture capacity, not proof that arithmetic responses have retired. Never substitute a fixed cycle delay or `!ctrl_busy` for the ready handshake.
7. `WAIT_TILE`: after the last DOT, wait for outer `tile_done`, or error. Nonfinal tile completion means online/numerator state committed. Final completion additionally means the full output was accepted and the last AXI B response succeeded. Intermediate score/capture/PV completion is insufficient.
8. `COMPLETE`: emit `{job_id, context_id, status}` and counters, then release ownership. Fault closes the whole context; partially written output is invalid. No automatic retry of a suffix after a fault.

Keep all VALID payloads stable under backpressure. Production enables for the test-only arithmetic response/request throttles are constant enabled; `flush` is not a runtime pause or cancellation mechanism. Initialization retains reset followed by 96 invalid mesh flush cycles. Do not locally reset an AXI master with accepted AR/AW/W still outstanding; coordinate fabric reset or first drain outstanding traffic. An absent RLAST/B response may require external recovery: the current blocks do not promise bounded completion under a permanently broken slave.

## Context continuation is necessary but not sufficient

Current `controller_online_softmax` checks unchanged Q/K head dimension, causal flag, query base/end, KV length and exactly previous key base +16. `controller_attention` also checks V dimension, valid history, finality and fresh starting at key 0. Arithmetic history commits at internal final handshakes; the outer final completion remains the only externally usable successful completion.

Those checks cannot prove that Q contents are unchanged, that the same logical head supplied a later K/V tile, or that an allocator has not reused an address. The proposed frontend must bind `context_id` and immutable Q allocation identity/generation for the context lifetime, while the host must maintain actual content ownership. Equal pointers alone do not prove equal data. Start fresh for every new head or query block, and never continue after a final tile. Initially reject descriptor interleaving across contexts rather than claiming multi-context state storage.

## Integration gates and required evidence

1. Standalone Q/K reader: randomized AXI and SRAM backpressure, dimensions 16/64/128, cross-page bursts, sticky payloads, invalid spans/dimensions, RRESP and early/late RLAST faults, no writes until complete data validated, full address/data mapping checked independently.
2. Connect reader to existing wrapper in a new isolated top; compare SRAM row contents and every accepted PE slice against the existing C++ oracle. Make no production changes yet.
3. Implement descriptor validator plus slice dispatcher; mutate live descriptors after acceptance, test bad context before any memory access, test final response stalls, and demonstrate no manual C++ command/preload injection is required.
4. Connect shared read arbitration with correct owner routing; Q/K preload must finish before V read begins in the first design. Explicitly test burst ownership, errors and quiescent reset. Integrate output DMA completion without optimistic early success.
5. Only after independent combined acceptance, add a default-off production frontend and MMIO capability/ABI. Legacy ID0 DMA and ID1 IFETCH routing must remain correct; do not add an ID2 response to the existing `!isFetch` legacy path. Then elaborate, regress, implement, audit timing/CDC and export an experimental bitstream separately.

Reference implementation evidence: `controller_score_capture.sv` (credit/wave guards), `controller_score_finalize.sv` and `score_finalize.sv` (slice/scale/mask), `controller_online_softmax.sv` and `controller_attention.sv` (history), `writeback_controller_attention.sv` (preload exclusion and final B completion), and `test_writeback_controller_attention.cpp` (preload mapping and command handshake oracle), all under `prototypes/standard_attention`.

## Independent review of the standalone Q/K reader added this stage

Read-only review of `AttentionQKFetch.scala` found no blocking transport defect. `headDim << 6` gives the byte span, `headDim << 1` gives 32/128/256 output rows, and the 9-bit remaining/row counters represent 256 correctly. The 8-bit memory write index wraps only after writing the last slot 255; no subsequent valid read writes that wrapped slot. An exact end-of-address-space valid transfer may wrap the next-address register after its final AR, but no further AR is issued for that job. Full-width last-byte validation rejects true overflow.

The reader holds an issued AR descriptor stable, limits bursts to 16 beats and a 4 KiB boundary, and serializes responses. Any non-OKAY response or early/late RLAST poisons the tile, suppresses output, and drains the accepted burst through RLAST. It never emits SRAM rows until all reads have been validated. `done` is generated by the final SRAM output handshake, not the last memory response. Reset during a pending locally buffered output is safe only after external traffic is quiescent.

The independent C++ test checks every row/lane with an identifiable FP16 pattern, all supported dimensions, legal top-of-address-space end, cross-page requests, descriptor mutation, randomized AR/R/output stalls, invalid dimension/alignment/overflow, and four response faults. The root acceptance run at `/tmp/fsa-attention-qk-fetch.Radzf0` reported 20 successful jobs, 42,496 checked FP16 words, 187 bursts and 10 rejection cases. This is transport simulation evidence, not production integration or FPGA timing evidence.

`examples/standard_attention/qk_layout.py` was also inspected: CPU FP16 inputs only, matching supported dimensions, at most 16 rows per tensor, finite normal-or-zero values, explicit +0 padding, reversed query rows per slice and normal key rows. It does not silently quantize, allocate device memory, or treat padding as a mask. The RTL transport intentionally does not reinterpret FP16 payloads; a malicious/nonconforming producer is not made numerically safe by this loader. Arithmetic acceptance and full descriptor/context checks remain separate gates.
