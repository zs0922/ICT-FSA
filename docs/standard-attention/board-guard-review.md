# Guarded attention acceptance

Baseline `9124880b`. New isolated wrappers add fixed physical span validation,
automatic 96-cycle startup and AXI write-response identity without changing the
existing MMIO top, PE pipeline or NM37 production configuration.

Independent root acceptance used frozen current sources:

| Run | Result directory | Acceptance |
|---|---|---|
| Physical/startup | `/tmp/fsa-board-guard.5JiBSm` | 6,561 descriptors; zero/nonzero/invalid windows; 2 startup sequences, exact 96-edge readiness |
| Write ID | `/tmp/fsa-write-id-guard.3y4uMg` | 3,690 checks; 23 legitimate B and 7 quarantined B; partial-W gaps and same-edge completion |
| Complete guarded attention | `/tmp/fsa-guarded-mmio-attention.0o6vAG` | 29 successful tiles, 17 final jobs, 6 fault/rejection cases |

All runners exited zero and verified source hashes after execution. The complete
run recompiled current Scala classes, generated real arithmetic and compiled the
full guarded top. The earlier `v7Mhl1` diagnostic passed numerical tests but
failed its post-run hash because a fault-policy comment changed during execution;
it is excluded from acceptance and superseded by the frozen run above.

## What changed and why

Caller-provided allocation limits alone did not protect against narrowing a
64-bit descriptor address into a smaller board address. The new physical guard
checks supported dimensions, alignment and 65-bit end addresses against a fixed
hardware window, before core admission. The default window is 256MiB, independently
of caller claims. Nonfinal output addresses are ignored because no output is
written. Actual board-width conversion remains unimplemented.

The former caller-managed flush could allow premature submission in a board
wrapper. Startup now generates 96 complete flush edges and gates both VALID and
READY at control ingress until initialized. This does not authorize local runtime
reset while transactions are outstanding.

The writer previously had no BID input. The new guard exposes AWID=0 and accepts
only that ID after AW and WLAST have completed. Wrong/early responses are consumed
without becoming successful writer responses, and cannot release real ownership.
Review additionally caught a partial-W-before-AW gap in busy tracking; tracking
any accepted W now preserves ownership across such gaps, with a regression case.

Guard errors immediately suppress new descriptors and completion, and remain
sticky. Already-started bounded tiles may continue memory work; no offered VALID
is withdrawn, no writes are rolled back, and all output of a faulted task is
invalid. A missing legitimate response requires coordinated recovery.

## Actual core integration coverage

The runtime retains d16/d64/d128 causal/noncausal padded cases, d64/value16,
empty query/KV and three successive KV tiles (45 keys). All descriptors and
completion checks use actual AXI-Lite transactions. New fixtures reject QK, V
and final output outside the physical window despite a forged larger caller
aperture, and isolate a wrong final BID. The existing invalid-dimension and
BRESP-error cases remain. No descriptor/core commands bypass MMIO.

The run produces 14,592 successful FP32 outputs. Total W traffic is 1,888 beats
(15,104 values), including 512 values from two failed jobs (BRESP and wrong BID).
Those failed memory side effects are excluded from success counts. The wrong-BID
fixture ends without pretending the missing true response drained or locally
resetting the core. Standalone transport tests check later correct-response drain.

Other counters: 980 AXI-Lite writes, 14,063 reads; 512 memory AR, 7,200 R beats,
137 AW/B, 247 W-before-AW handshakes. The 78,780 simulated clocks include setup,
stalls, resets and polling across all fixtures; they are not an attention latency
or hardware-throughput measurement.

Numerical checks retain the pre-existing thresholds. Against C++ true-exp using
rounded scores, maximum mixed error is `2.57985208e-5` and absolute error
`2.59773347e-5`. The first captured 256-value task has zero mixed difference from
the PWL/NR oracle; independent direct FP64 attention has maximum absolute/mixed
error `2.47212203e-5` (limit 0.002). FP64 capture coverage is one d16 tile only.

See [evidence manifest](evidence/board-guard-checkpoint/manifest.json),
[source/contract review](board-guard-contract.md), and
[reproduction commands](../../prototypes/standard_attention/GUARDED_MMIO.md).

## Remaining work

The guards are simulated around real arithmetic, but the production integration
is not implemented: full-page AXI control decoding, diplomacy ID remapping and
width negotiation, HBM startup, board clock/reset/CDC and legacy/standard mode
selection remain. Then full-system simulation, synthesis/place-and-route and
operator-confirmed board tests are required. No new bitstream, 150MHz timing pass
or pretrained causal model execution is claimed. No push or board programming.
