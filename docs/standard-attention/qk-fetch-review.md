# Q/K loader and host layout acceptance

Baseline: `37663d73`. This checkpoint adds an isolated Q/K AXI reader and host
packing, and defines the future descriptor/dispatch contract. It does not yet
replace the complete-attention testbench preload or issue production commands.
Legacy RTL, PE pipeline, board builds and previous results are unchanged.

## Integration findings

The real controller test loads slice `s` at scratchpad rows `32*s..32*s+31`:
16 reversed-query Q rows followed by 16 normally ordered K rows. Each row contains
16 feature values of FP16 and exactly matches one 256-bit AXI beat. The new host
packer explicitly emits this layout, including all dimension slices and +0 tail
padding. Mask metadata remains separate; zero padding alone is not causal masking.

The attention wrapper permits scratchpad writes only before begin. A dispatcher
that begins computation before loading Q/K would block its own preload. All
preload writes must complete before begin; subsequent LOAD/reserve/DOT issue must
follow ready handshakes, not guessed cycle delays or controller-idle alone.
Likewise complete descriptor and context validation must precede Q/K reads, not
rely solely on inner guards that execute after preload. These requirements are
specified in the [dispatch contract](descriptor-dispatch-contract.md); the
production validator/state machine is not implemented in this checkpoint.

## Independent frozen-source result

Root run `/tmp/fsa-attention-qk-fetch.Radzf0` rebuilt current Scala and generated
RTL, exited zero, and verified all source hashes after execution.
[Evidence manifest](evidence/qk-fetch-checkpoint/manifest.json).

| Check | Result |
|---|---:|
| Successful loads, head dimensions 16/64/128 | 20 |
| Accepted FP16 values | 42,496 |
| AXI bursts including fault/reset traffic | 187 |
| Rejected descriptor/response cases | 10 |
| Backpressure observations | 1,385 |
| CPU packing tests / shape combinations | 3 / 15 |
| Actual write-sink bytes versus host packer | 1,024 bytes, exactly equal |

The RTL test checks all row addresses, raw FP16 payloads, full-tile validation
before first output, held AR/data under stalls, 16-beat/4KiB splits, descriptor
mutation, maximum legal inclusive address, overflow, misalignment, RRESP and
early/late RLAST errors. Recovery resets only after reads drain. The cross-language
capture contains 32 rows / 512 FP16 values; CPU tests additionally check all
slices, unequal/empty row counts, noncontiguous inputs, signed zero, dtype and
unsupported numerical input rejection. Fixture cycles (8,058) are not performance.

An independent source review checked width arithmetic, last-row wrap behavior,
burst geometry, error drain and output completion. No blocking implementation
issue was found. RTL transports raw bits, so host finite/normal/zero checks are
not hardware validation and cannot be bypassed while claiming that domain.

## Next gate

[Reproduction and protocol](../../prototypes/standard_attention/QK_FETCH.md).
Connect this loader to actual BankedSRAM, add full descriptor validation and
autonomous slice issue, then compare full attention memory output with the
existing numerical oracle without C++ preload/command injection. Board shared AXI,
MMIO, allocation/context ownership, full-system legacy regression and physical
implementation remain outstanding. No new bitstream, board or real-model result
is claimed by this standalone loader acceptance.
