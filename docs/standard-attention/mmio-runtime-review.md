# Real MMIO attention runtime acceptance

Baseline `66768447`; root independent frozen-source run:
`/tmp/fsa-mmio-attention.08depf`, exit 0. Current Scala classes were recompiled,
real arithmetic RTL generated and the complete `mmio_shared_attention` top
compiled afresh. Post-run source SHA256 verification passed. Diagnostic agent
runs were not substituted for this acceptance.

| Check | Result |
|---|---:|
| Successful KV tiles / final jobs | 29 / 17 |
| Successful FP32 output values | 14,592 |
| Rejected/faulted jobs | 2 |
| AXI-Lite writes / reads | 868 / 13,855 |
| Memory AR / R beats | 506 / 7,136 |
| Memory AW / W beats / B | 134 / 1,856 / 134 |
| W handshakes before AW | 244 |
| Testbench clocks, including control/stalls/reset | 76,464 |
| C++ rounded-score true-exp maximum mixed error | 2.57985208e-5 |
| C++ rounded-score true-exp maximum absolute error | 2.59773347e-5 |
| First capture direct FP64 maximum absolute/mixed error | 2.47212203e-5 |
| First capture PWL/NR oracle mixed error | 0 |

All descriptor words, START, STATUS, completed ID and ACK traverse actual
AXI-Lite. Success requires no busy/pending/error, matching identity, and final
successful B before DONE. No direct descriptor or compute-command injection is
used. Coverage includes d16/d64/d128, causal/noncausal padding, d64/value16,
empty query/KV, and three consecutive KV tiles (45 valid keys), plus reset
recovery. Each job handles one physical query block, not a full model sequence.

An invalid head dimension (32) reports sticky core error before any memory
request. A failed final B reports ERROR despite 256 FP32 values already having
been written. Those values are excluded from the 14,592 successful values:
1,856 W beats × 8 values = 14,848 total written values. ACK cannot clear either
fault; coordinated drained reset plus 96 flush cycles restores operation.

The C++ numerical checks cover actual accepted AXI W data against an independent
sliced-FP32/PWL64/PV/reciprocal reference (fixed mixed limit 5e-7) and true-exp
reference over rounded scores (fixed mixed limit 0.002). The separate Python
check evaluates the first captured d16, noncausal 16×16 task directly in FP64
from quantized inputs, without reusing rounded scores or PWL constants. It covers
256 values only and does not expand the other fixtures' precision claims.

Evidence and source/tool hashes are in
[evidence/mmio-runtime-checkpoint/manifest.json](evidence/mmio-runtime-checkpoint/manifest.json).
[Reproduction](../../prototypes/standard_attention/MMIO_RUNTIME.md) and
[independent contract/source review](mmio-runtime-contract.md) describe the checks.

This is isolated RTL simulation with behavioral memory, not Python driving a
physical device. It establishes neither 150MHz timing nor wall-clock performance.
Production G2/G3, BAR/master adaptation, physical address and BID protection,
reset/CDC, implementation, board tests and real-model integration remain pending.
See [board-embedding-plan.md](board-embedding-plan.md). No push or programming.
