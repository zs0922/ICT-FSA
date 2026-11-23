# Guarded MMIO attention prototype

`guarded_mmio_attention.sv` combines the real attention core and SA01 mailbox
with fixed physical-memory admission, automatic startup and write-ID protection.
The existing `mmio_shared_attention` and NM37 production configuration are unchanged.

The local control interface is still AXI-Lite32 with an 8-bit page offset. No
production page decoder, diplomacy bridge, CDC or HBM connection is provided.
Memory addresses remain 64 bits; do not connect them by truncation. The fixed
physical window defaults to `[0, 0x10000000)` (256MiB); the caller's allocation
window is checked separately by the core. QK, V and final-output spans must pass
both checks before any core descriptor admission. Invalid physical descriptors
are consumed locally and produce sticky error without starting the core.

The caller supplies one coordinated reset; the wrapper automatically supplies
96 complete flush clocks before opening AW/W/AR control ingress. `initialized`
is an observation, not a command. Offered AXI control requests remain unaccepted
until startup finishes. No runtime local-reset/cancellation operation is added.

The write guard adds local `aw_id=0` and consumes `b_id`. It passes owned
responses unchanged; bad IDs and premature/unsolicited B responses are isolated.
Both immediate and sticky write faults feed the MMIO error path and suppress
successful completion. Read IDs continue through the existing shared-read router.
New jobs are blocked on fault. Already-started bounded work may finish further
memory operations; its entire output must be discarded. An absent correct B
can leave ownership outstanding, requiring a coordinated fabric reset.

Run from the repository root using the full-core tool environment described in
[MMIO_RUNTIME.md](MMIO_RUNTIME.md):

```bash
bash prototypes/standard_attention/run_board_guard.sh
bash prototypes/standard_attention/run_attention_write_id_guard.sh
bash prototypes/standard_attention/run_guarded_mmio_attention.sh
# Use the fresh Results directory printed by the final runner.
RUN=/tmp/fsa-guarded-mmio-attention.REPLACE
"$FSA_CONST_PYTHON" examples/standard_attention/verify_mmio_attention.py "$RUN"
"$FSA_CONST_PYTHON" examples/standard_attention/verify_attention_readback.py "$RUN"
```

The first two commands check transport/startup/physical boundaries without
arithmetic. The third recompiles the real controller/PE/arithmetic and runs
attention entirely through AXI-Lite, including three forged-aperture descriptors
and a wrong final BID. Its last fault fixture deliberately does not pretend the
missing correct response has drained. It ends without issuing a local reset.

See [review and evidence](../../docs/standard-attention/board-guard-review.md)
and [contract](../../docs/standard-attention/board-guard-contract.md).
This is not yet an NM37 bitstream, whole-model test or 150MHz timing result.
