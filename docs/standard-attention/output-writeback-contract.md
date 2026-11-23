# Attention output writeback contract

Audit baseline: `d3cb46ce`. The existing memory-fed prototype is simulation-only;
its final output remains a stream. The output-writer work following that baseline
is an isolated transport milestone. This document defines the connection contract,
not a claim that the writer is connected to production FSA, HBM, MMIO or a model.
No PE pipeline, legacy instruction format, or existing board bitstream changes are
required by the layout below.

## What the final stream means

Source: `prototypes/standard_attention/controller_attention.sv` and `normalize.sv`.
Only the last KV tile emits normalized attention output. Intermediate KV tiles
update online softmax/PV history and can pulse `tile_done` without any final output.
For one query block, the final stream contains exactly `value_dim` accepted beats,
where `value_dim` is 16, 64 or 128. Each beat is one feature across 16 query lanes:

- `out_index` is the feature number, strictly 0 through `value_dim - 1`.
- `out_bits[32*r +: 32]` is the FP32 result for local query lane `r`.
- A beat transfers only on `out_valid && out_ready`; the producer must retain
  valid, data and index under backpressure.
- `out_keep = max_valid` describes rows with at least one valid key in accumulated
  softmax history. It is **not** a byte-write mask or simply the query-tail mask.
  A query inside the requested range can still have no valid keys (empty KV or a
  fully masked row). No packed removal of rows is permitted.
- The normalizer emits literal positive zero (`32'd0`) for every invalid row.
  The writer copies all 16 lanes unchanged: it neither consumes `out_keep` as a
  strobe nor converts, masks or validates floating-point values.

These guarantees require a valid complete producer job. A transport writer alone
cannot prove that its input was produced by attention, that invalid rows are zero,
or that data are finite. Numeric validation belongs to the compute stage and
software acceptance tests.

## Device layout and host decoding

For one query block at `output_address`, the required byte address is:

```
output_address + feature * 64 + query_lane * 4 + byte_in_fp32
```

FP32 bytes are little endian. Total storage is 1024, 4096 or 8192 bytes for
`value_dim` 16, 64 or 128 respectively. On the NM37 256-bit bus each feature is two
32-byte beats: lanes 0–7 first, lanes 8–15 second. Full-beat writes use all byte
strobes, including padded/empty rows. AW bursts must respect the bus width,
maximum burst length and 4 KiB boundary; base alignment does not by itself prevent
a later page crossing.

For a future tensor containing several query blocks, use explicitly allocated
`[query_block, feature, query_lane]` tiles, with offset
`query_block * value_dim * 64`. This is a proposed host allocation rule, not an
implemented multi-block descriptor engine. Output must not overlap live Q, K, V,
instruction or other output buffers. Descriptor validation must check allocated
span, actual supported device capacity and inclusive-end overflow, not just the
AXI address width.

`examples/standard_attention/output_layout.py` decodes one complete tile to an
owned CPU FP32 `[16, value_dim]` tensor. It requires the caller's explicit
`completed=True`, exact byte count and a supported dimension, rejects non-finite
values, and preserves all rows. This argument is a caller assertion, not proof
of hardware identity or completion. Query-tail cropping and multi-block assembly
belong to the model adapter; neither causal masking nor dropping rows can be
inferred from a zero value. Include device readback and decoding in end-to-end
measurements.

## Completion, failure and ownership

Three events must stay distinct:

1. The compute stage accepts its last normalized output beat.
2. The writer has delivered all write data to AXI.
3. Every corresponding AXI B response has completed successfully.

Only event 3, together with success of the rest of the task, permits publishing the
output tensor and releasing buffers. Existing `controller_attention.tile_done`
tracks event 1 on a final tile; wiring it directly to host-visible job completion
would be wrong. A future coordinator must remember compute and writer completion
independently, combine all errors, and keep the job busy until both settle. Writer
completion is not by itself proof that the whole attention job passed.

Any compute protocol/numeric error, malformed output index/length, external abort,
or AXI error invalidates the **whole job**, even if earlier writes already reached
memory. Buffering a complete tile before the first AW can avoid writes after an
incomplete/invalid input stream, but cannot make the external memory transaction
atomic: a later B error can occur after preceding bursts were written. Do not
present partially written memory as a valid result or retry into a live consumer.

Once AW or W is asserted, backpressure or a later fault does not authorize
withdrawing it. Accepted transactions must finish their required data/response
handshakes before local reset or reuse. Resetting only the writer while a slave
retains a transaction risks corrupting the next job. Recovery requires established
bus quiescence or a coordinated reset of the relevant fabric. A missing slave
response may require system recovery; this contract does not imply a timeout or
cancellation mechanism. Shared-bus integration must route responses by the
negotiated master-local ID and arbitrate AW/W coherently; never borrow the legacy
read-only ID1 demultiplexer for write responses.

## Current isolated writer behavior

`generators/fsa/src/main/scala/fsa/frontend/AttentionOutputWrite.scala` implements
only a 256-bit transport with `start(address, valueDim)`, 512-bit `in(data,index)`,
and AW/W/B channels. It buffers the complete input tile before issuing writes.
Unsupported dimension, 32-byte misalignment, inclusive-end address overflow or
out-of-order input index enters sticky fault with no writes for that tile.
After collection it issues one outstanding INCR burst at a time, at most 16 beats
and never across 4 KiB. AW and W progress independently. `done` pulses only after
the final OKAY B handshake; any non-OKAY B response faults and prevents subsequent
bursts. Prior writes are not rolled back.

There is no abort port, timeout, job ID or AXI ID port in this isolated component.
Missing producer beats can leave it collecting indefinitely. Extra producer beats
after the configured count are not accepted; the writer does not diagnose a
later upstream error. In future integration, a compute fault while collecting
requires explicit coordinated recovery, and a compute fault after writes start
must not cancel pending AXI traffic. A wrapper must not rely on writer `done`
alone to certify an attention job. The adapter to a production AXI master must
supply and validate negotiated IDs and any remaining bus metadata.

## Gates before production integration

- Standalone transport tests: all three dimensions, exact byte/word order, 4 KiB
  splits, random AW/W/B stalls, repeated jobs, descriptor mutation after acceptance,
  invalid dimensions/alignment/overflow/index, and B-error/abort/reset handling.
  Verify no completion before the final successful response and no withdrawal of
  pending valid transactions. Record observed behavior rather than assuming that
  every possible malformed AXI slave can be recovered locally.
- Connect the real memory-fed attention output to the writer and inspect final
  memory bytes against the existing numerical oracle, including empty rows,
  query padding, unequal Q/KV lengths and late faults. A standalone writer pass
  does not establish this integrated numerical result.
- Add job descriptor/ownership, bounds checks, optional production AXI wiring and
  explicit host-visible completion/error status. Preserve existing default-off
  legacy behavior and test memory contention and reset across the full path.
- Only then perform full accelerator regressions and physical implementation.
  Isolated simulation does not establish board timing, resource usage, FPGA
  throughput, end-to-end model correctness, or a new usable bitstream.
