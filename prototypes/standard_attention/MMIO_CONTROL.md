# Experimental SA01 AXI-Lite attention control

This gate adds a 256-byte, 32-bit AXI-Lite descriptor mailbox and a host protocol
client. `mmio_shared_attention.sv` connects the mailbox to the real autonomous
shared-read datapath. It has structural lint coverage only; full arithmetic
execution submitted through AXI-Lite is the next runtime gate.

No board BAR address has been assigned. Do not send these register writes to
existing A150/IFETCH images. SA01 is a capability/version identifier, not a unique
bitstream identity. Production DMA, IFETCH and board profiles are unchanged.

## Reproduce from repository root

```bash
# RTL mailbox with a simulated core contract; creates a fresh result directory.
bash prototypes/standard_attention/run_attention_mmio.sh
# CPU protocol, packing, repeated context, timeout and failure tests.
python3 examples/standard_attention/test_mmio.py
# Use the actual path printed by run_attention_mmio.sh.
python3 examples/standard_attention/verify_mmio_capture.py /tmp/fsa-attention-mmio.XXXXXX/descriptor-snapshot.bin
# Structural connection to previously accepted real generated arithmetic RTL.
# First run SHARED_READ.md if that result directory is unavailable locally.
bash prototypes/standard_attention/lint_mmio_shared.sh /tmp/fsa-shared-attention.XXXXXX
```

The lint command checks both current source hashes and generated RTL hashes
against the shared-read acceptance manifest. It refuses mismatched prior output;
it does not silently elaborate or use an arbitrary old JAR. This is structural
lint of reused accepted RTL, not a fresh synthesis, board build or numerical run.
The mailbox tests require Verilator/g++; Python tests use only the standard library.

## Register page

| Local offset | Purpose |
|---|---|
| 0x00 | Read SA01 capability, 0x53413031 |
| 0x04 | Read ABI version, 1 |
| 0x08 | Read status: bit0 occupied/core busy, bit1 pending, bit2 completed, bit3 fault |
| 0x0c | Full-word write 1 START or 2 ACK; reads return zero |
| 0x10 / 0x14 | Submitted / completed job ID |
| 0x18 | Sticky error code: 1 core fault, 2 unexpected completion, 3 job mismatch |
| 0x80–0xe4 | 26 descriptor words; layout in [contract](../../docs/standard-attention/mmio-contract.md) |

AW/W may arrive separately. Every accepted pair commits once and receives one B
response. Reads capture a stable snapshot until R handshake. Shadow writes honor
byte strobes; control commands require full strobes. Unknown, unaligned, read-only,
busy-state or invalid command writes return SLVERR. No invalid request becomes a
silent success. START captures the shadow descriptor; pending/active/unacknowledged
completion/fault states reject further shadow writes or START. ACK clears only a
successful idle completion, not a fault or active task.

The core checks numerical dimensions, causal/context semantics and memory bounds.
The mailbox additionally rejects bits that would otherwise be truncated and
nonzero reserved words. A pending descriptor remains stable until accepted, even
if a core error occurs; coordinated recovery is required if acceptance cannot
proceed. There is no software reset or cancel operation.

## Host API and limits

`examples/standard_attention/mmio.py` provides `pack_descriptor` and
`DescriptorPort`. It requires an explicit page base and an exclusively owned,
ordered `read32/write32` transport whose writes wait for a response and raise on
bus errors. **The existing XDMA mmap API does not provide this contract directly**;
no physical transport adapter is supplied or silently assumed here.

The client validates before writing, checks capability/version, holds at most one
in-flight descriptor, checks completed job identity, and commits continuation
history only after successful ACK. Timeout or transport/core error poisons reuse;
it never retries, resets hardware, frees allocations or invokes CPU attention.
Retain buffers until external quiescence/recovery is established. Reported host
control submit/wait durations exclude tensor transfers and computation preparation
and are not full attention performance.

`mmio_shared_attention` top-level `busy`, `tile_done` and `protocol_error` are
**datapath probes**, not the complete mailbox state. Software must read STATUS;
pending/unacknowledged completion or a local mailbox fault may not appear on those
pins. Board integration must add address decoding, reset/flush sequencing, actual
AXI master/ID negotiation and resource ownership. No bitstream is produced here.
