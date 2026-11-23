# SA01 mailbox acceptance

Baseline: `d0aca066`. The root integrator independently ran frozen-source tests
in `/tmp/fsa-attention-mmio.edrtRg` and structural lint in
`/tmp/fsa-mmio-shared-lint.Jbivy1`. Both exited zero and passed source hash checks.
[Evidence manifest](evidence/mmio-checkpoint/manifest.json) preserves results,
source/tool hashes, descriptor capture and Python checks.

## Results

| Check | Accepted result |
|---|---|
| AXI-Lite simulated-core test | 282 writes, 59 reads, 41 rejected writes, 8 descriptor handshakes |
| Backpressure | 1,128 B-stall cycles, 236 R-stall cycles |
| Python host protocol | Six test methods, nine head/value dimension combinations |
| Cross-language ABI | Actual RTL accepted snapshot equals Python packing, all 26 little-endian words |
| Real-core wrapper | Structural lint passed using hash-verified prior generated RTL |

AW and W are independently buffered and paired exactly once. B/R snapshots hold
under backpressure; shadow byte strobes, invalid/unaligned/read-only offsets,
malformed descriptor high bits and reserved words are checked. START locks the
snapshot and pending/active/unacknowledged states reject mutation. Tests include
zero-latency descriptor acceptance/completion, core error while pending,
START/unexpected-completion collision, ACK/core-error collision, incorrect job
identity, sticky failure and coordinated reset recovery.

Test drafts initially expected different control-read/ACK behavior. Review fixed
the expectations to the documented protocol: control reads return zero, faulted
ACK returns SLVERR and cannot clear errors. No RTL rule was relaxed to pass tests.

The host client checks capability/version and validates descriptors before I/O.
It verifies submitted/completed IDs, acknowledges success before advancing its
continuation context, and refuses reuse after timeout or I/O/core faults. No
automatic reset, retry, allocation release or software fallback exists. CPU tests
use an explicitly fake transport; its timing is not FPGA performance.

## Scope and remaining gate

The AXI-Lite test models the core interface; it does not execute PE arithmetic.
`mmio_shared_attention.sv` wires the mailbox to the full previously validated
shared-memory datapath. Only the wiring/width/syntax lint gate was executed for
that wrapper, reusing verified generated RTL rather than claiming a fresh
elaboration or numerical run. The next runtime test must submit attention through
AXI-Lite and compare actual memory outputs and completion registers.

No BAR address has been assigned and no production AXI4FSA/NM37 wiring changed.
Top-level busy/error/done are datapath observations, while full mailbox state is
in STATUS. The abstract host transport requires response-aware writes; existing
XDMA mmap does not directly satisfy that API. Board interconnect/address decode,
reset/flush sequencing, host/device allocation ownership, legacy regression and
physical implementation remain required before a new experimental image or real
model result can be claimed. Existing PE depth and prior builds are preserved.
