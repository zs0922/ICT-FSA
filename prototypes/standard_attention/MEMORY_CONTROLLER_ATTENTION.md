# Memory-fed V attention prototype

This checkpoint replaces direct V injection with actual read requests to an AXI
behavioral memory. The integrated read data bus is 256 bits, matching the NM37
HBM/FSA path. It is not yet connected to the board crossbar or legacy DMA node.

## Reproduce

```bash
for BITS in 64 256 512; do
  FSA_VALUE_DATA_BITS="$BITS" bash prototypes/standard_attention/run_attention_value_fetch.sh || break
done
bash prototypes/standard_attention/run_memory_controller_attention.sh
# Use a Python environment containing torch and numpy:
python3 examples/standard_attention/test_value_layout.py
```

Environment/cache overrides and fresh output directories follow
`CONTROLLER_ATTENTION.md`. Every RTL runner compiles current sources, checks
arithmetic/class origins where applicable, and verifies source hashes after tests.
The memory-integrated runner retains real SRAM/controller/PE computation; only the
external memory device is modeled by C++.

## Packed V format

`examples/standard_attention/value_layout.py:pack_values` explicitly accepts a CPU
FP32 `[key, feature]` tensor, dimensions16/64/128, and returns immutable packed
bytes. It does not upload data, invoke FPGA work, or provide a software fallback.
The format is little-endian FP32 `[key_tile][feature][key_lane]`:

```
byte_offset = tile * value_dim * 64 + feature * 64 + key_lane * 4
```

Each feature vector has 16 key values. On AXI256 its low-address beat contains
keys0..7 and its second beat contains keys8..15. Tail keys are padded with +0;
empty KV produces one zero tile. A tile occupies1024/4096/8192 bytes. Packing
is a new explicit host-side operation and must be included in end-to-end timing.
Inputs are not silently converted from FP16 or moved from a GPU; nonfinite and
subnormal values are rejected to match the current PV input contract.

## Reader and descriptor ownership

`AttentionValueFetch` is a Chisel module in the frontend source directory but is
**not instantiated by legacy AXI4FSA**. It supports 64/256/512-bit data ports,
beat-aligned addresses and value dimensions16/64/128. It checks inclusive end
address overflow, issues one outstanding INCR burst of at most16 beats, and
splits at4KiB boundaries. A production endpoint must also support the resulting
maximum burst size (512 bytes for the integrated256-bit variant); standalone
64/512-bit tests do not establish compatibility with a particular board. The entire tile (at most8KiB) must arrive with correct
RRESP/RLAST before any512-bit V vector is exposed. Output index/data are stable
under backpressure. Storage is described in RTL; no BRAM mapping or resource
utilization is asserted without implementation reports.

The memory wrapper first accepts and latches the compute/V descriptor. Only after
compute validation settles does it start the reader. Invalid compute descriptors
therefore issue no memory request. Matrix commands/reserve remain disabled until
the reader has accepted and checked its own descriptor. Live address/dimension
changes cannot alter the running fetch. Completion requires both compute completion
and final V-vector retirement. The old `tile_done` vs final-task distinction in
`CONTROLLER_ATTENTION.md` still applies.

Addresses are64-bit in this test harness. Arithmetic overflow checks do not prove
an address belongs to a real allocation, the34-bit advertised aperture or the
physical HBM capacity. A future production descriptor endpoint must validate
allocated spans before starting. Do not treat this prototype port as a safe
unrestricted host-facing memory command interface.

## Fault and reset contract

- Invalid read descriptors cause a sticky fault and no AR request.
- RRESP errors stop further bursts; the currently accepted burst is drained.
- Early RLAST faults. Missing RLAST faults and keeps draining until a last beat
  arrives; there is no timeout watchdog or automatic recovery.
- No V is exposed after a bad response, even if earlier bursts were valid.
- Runtime compute errors do not cancel an already started fetch: the reader
  completes the bounded tile's remaining reads and then cannot forward V. This
  preserves ARVALID and response obligations. No next job can start until reset.
- Reset is permitted only after the memory interface is quiescent, or with a
  coordinated fabric reset that eliminates late responses. Local reset is not
  an AXI cancellation mechanism. The tests drain outstanding traffic first.
- Reset also invalidates compute histories and requires96 mesh flush cycles.
  Any partial final attention output must be discarded on failure/reset.

## Remaining production work

See the [source audit](../../docs/standard-attention/production-integration-audit.md).
The current memory port has no board-level ID arbitration or writeback interface.
Embedding it in the real NM37 diplomacy graph, allocating/routing IDs, validating
full job descriptors, loading Q/K through production DMA, writing normalized outputs
and waiting for B responses are still required. GQA, KV-cache scheduling and model
integration remain higher layers. Existing MMIO/ISA, IFETCH, board builds and
bitstreams are unchanged; this is not an A150 timing or performance result.
