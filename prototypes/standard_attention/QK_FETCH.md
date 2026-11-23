# Standalone Q/K tile loader

This isolated component reads a packed Q/K tile over AXI256 and presents full-row
scratchpad writes. It is not yet wired into the complete attention wrapper or
production FSA. Existing controller, PE pipeline, board builds and results remain
unchanged.

```bash
bash prototypes/standard_attention/run_attention_qk_fetch.sh
python examples/standard_attention/test_qk_layout.py
# Replace with the fresh directory printed by the RTL runner:
python examples/standard_attention/verify_qk_capture.py /tmp/fsa-attention-qk-fetch.XXXXXX/actual-qk.bin
```

Use the existing Scala/Chisel/firtool/Verilator toolchain and a CPU Python
interpreter containing PyTorch/NumPy. Each RTL invocation creates a fresh output
directory and verifies current source hashes after the run. No hardware is used.

## Layout

The input to `pack_qk` is CPU float16 Q and K, each with 0..16 rows and a common
head dimension of 16, 64 or 128. Conversion to FP16 is explicit caller work and
must be included in end-to-end timing. The helper rejects non-finite and subnormal
inputs; zero (including signed zero) and normal FP16 values are retained.

Each 16-feature slice is 32 rows, each containing sixteen FP16 words:

```
row s*32+j:      Q[15-j, s*16:s*16+16]   (j = 0..15)
row s*32+16+j:   K[j,    s*16:s*16+16]   (j = 0..15)
```

Word 0 is the low 16 bits, little endian. Missing Q/K rows are padded with +0.
Padding does not replace causal/key/query validity metadata. Host code must keep
the actual row counts and absolute-position descriptor consistent.

Sizes are 1024/4096/8192 bytes and 32/128/256 scratchpad rows. `AttentionQKFetch`
transports bytes without FP conversion or transpose. Start address must be
32-byte aligned and the inclusive end address must not overflow. Production
allocation bounds, physical HBM capacity and descriptor context checks remain
mandatory before this start is issued.

## Completion and faults

The loader uses one outstanding INCR read burst, at most 16 beats, split at 4KiB.
It buffers and validates the entire tile before exposing any write. Output
addresses run from zero through `2*head_dim-1`, with stable data under downstream
backpressure. `done` follows the final accepted scratchpad row, not the last AXI R.

Non-OKAY RRESP or inconsistent RLAST poisons the session. An early RLAST ends the
faulted burst; a missing RLAST causes draining until a real RLAST arrives. No new
burst or scratchpad write is permitted after error; reset is required. Missing
responses may wait indefinitely. Never reset locally while the bus still owns an
outstanding transaction; quiesce or coordinate fabric reset first.

## Next connection

The existing attention wrapper accepts scratchpad writes only while idle. The
future dispatcher must validate the entire descriptor, preload all Q/K slices,
then issue begin and each LOAD → reserve → DOT handshake. Beginning compute before
preload would block the write port. See the [dispatch contract](../../docs/standard-attention/descriptor-dispatch-contract.md).
This standalone test uses a scratchpad-write sink, not the actual BankedSRAM;
combined numerical/PE verification is the next integration gate.
