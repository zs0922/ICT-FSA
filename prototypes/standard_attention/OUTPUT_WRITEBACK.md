# Experimental attention output writeback

This stage adds an isolated output writer, not a production DMA endpoint. It
leaves the existing PE, ISA, board memory fabric and generated images unchanged.
The prior complete attention simulation still terminates at a stream output;
connecting this writer to it and to the production interconnect is a later gate.

## Run from the repository root

```bash
bash prototypes/standard_attention/run_attention_output_write.sh
python examples/standard_attention/test_output_layout.py
# Use the fresh directory printed by the RTL runner:
python examples/standard_attention/verify_output_capture.py /tmp/fsa-attention-output-write.XXXXXX/writer-output.bin
```

The RTL runner creates a fresh `/tmp/fsa-attention-output-write.*` directory,
compiles current sources against the existing generator dependency JAR, and
records tool versions, source hashes and the post-run hash verification. Python
requires the existing NumPy/PyTorch environment. Neither command accesses a board.

## Wire format and ownership

One tile contains 16 query lanes and 16, 64 or 128 value features. Input feature
`f` contains query `q` at bits `[32*q +: 32]`. The byte layout in memory is
`output_base + f*64 + q*4`, little-endian FP32. A 256-bit AXI transfer contains
queries 0..7, then 8..15. Output allocation is `value_dim*64` bytes even when
only some query lanes are valid. Normalization produces zero for invalid rows;
the writer transports bits without numerical conversion or mask interpretation.

The destination must remain exclusively allocated until successful whole-job
completion or acknowledged failure recovery. Hardware address overflow checks
are not allocation bounds checks. The future descriptor endpoint must enforce
actual HBM capacity, valid allocation spans and non-overlap with live inputs.

The writer buffers a complete tile before any memory writes. It uses one
outstanding INCR burst, at most 16 beats, split at 4KiB boundaries. AW and W
handshake independently; valid payloads must remain stable under backpressure.
The final input vector is not completion. Every burst must receive an OKAY B
response; only the final successful response permits `done`.

A failed response poisons the session and blocks further bursts. Earlier writes
cannot be rolled back: discard the entire destination tile, including portions
that may already have reached memory. Do not release/reuse buffers on an early
compute `tile_done`. No watchdog or bus cancellation is provided; local reset
requires a quiescent bus or coordinated fabric reset.

`examples/standard_attention/output_layout.py` returns an owned contiguous CPU
FP32 `[16, value_dim]` tensor from a complete tile. Its explicit `completed=True`
argument is a caller contract, not a hardware completion check. Production host
integration must obtain that fact from the future combined completion endpoint.
Cropping invalid query lanes and multi-query-block assembly remain adapter work.
