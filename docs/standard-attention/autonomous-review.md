# Autonomous descriptor acceptance

This checkpoint starts from `3a80e6d9`. The root integrator independently rebuilt
and ran frozen sources in `/tmp/fsa-autonomous-attention.jAuj61`; the accepted
manifest and logs are in [autonomous-checkpoint](evidence/autonomous-checkpoint/manifest.json).
Agent diagnostic runs are excluded from acceptance evidence.

## What changed

Previously C++ loaded the actual scratchpad and individually issued LOAD,
reserve and DOT. The new wrapper validates and captures a descriptor, reads
packed Q/K through AXI into actual BankedSRAM, waits for complete preload, then
issues those operations itself on handshake. Existing compute and writeback
still determine completion; final success waits for the last successful B.
Host-side `TileDescriptor.validate` mirrors preflight bounds/context policy.

Static review checked descriptor guards against inner modules, 65-bit span
arithmetic, ownership, reset/drain rules and continuation history. No blocking
source discrepancy was found. See [contract](autonomous-contract.md).

## Accepted fixture results

| Item | Result |
|---|---:|
| Successfully completed KV tiles | 109 |
| Successfully completed final attention tasks | 30 |
| FP32 output values from successful tasks | 27,392 |
| Descriptor/context/transport rejection cases | 31 |
| Maximum true-exp mixed error | 2.57985208e-5 |
| Maximum absolute error against true-exp oracle | 3.31233497e-5 |

The mixed metric is `abs(actual-reference)/max(1,abs(reference))`, not the
historical board-script RelErr. The existing acceptance limits remain 0.002
against true exp and 5e-7 against the PWL/NR arithmetic oracle. No threshold was
relaxed. Three Python descriptor test methods exercise all nine supported
head/value dimension combinations and rejection/continuation policy. Separate
Python decoding checks the first completed output (256 FP32 values).

The 31 rejection cases comprise 20 descriptor faults, six continuation changes,
one closed context, one Q/K read response error, and three first/middle/last
write response errors. One additional read/reset-aborted task is not counted as
rejected or completed. Reset drains accepted transactions before assertion.

`finalwords=28160` includes 768 computed values belonging to three failed B
response tasks; only 27,392 are successful outputs. Actual AXI writes total
27,840 values, including 448 partial writes from failed jobs. Computation of an
output, or transmission of its final data beat, is not successful completion.
Raw/SRAM counters include computation in those failed jobs. Full raw summaries
and tool/source hashes are archived in the evidence manifest. Fixture cycles
include stalls, errors and resets and must not be reported as speed or throughput.

## Coverage and limits

All three Q/K dimensions, independent V dimension, causal/padding/empty cases,
unequal query/KV ranges and a 64-KV-tile stream are exercised. The latter is one
query block, not 1024 query rows or a model. Monitors reconstruct SRAM and PE
wavefront expectations from observed internal command handshakes. Live descriptor
poisoning checks captured fields and completion job ID. Invalid requests have
zero memory traffic. Exact aperture-end and adjacent input/output spans succeed.

This top rechecks Q/K RRESP and output B errors. V RRESP, malformed RLAST and
arithmetic exception tests remain in earlier component/integration checkpoints;
this run does not claim to repeat them. Memory models are behavioral, with
separate Q/K and V read ports. No production frontend, shared AXI routing,
physical timing/resource report, bitstream or real-model measurement is added.
Existing PE pipeline depth and previous source/build/test artifacts are preserved.

Next is shared AXI ownership and production command/completion integration,
followed by legacy/new-path regression and full physical implementation. Host
aperture/Q identity must not be mistaken for device-authenticated allocation or
immutable-data enforcement.
