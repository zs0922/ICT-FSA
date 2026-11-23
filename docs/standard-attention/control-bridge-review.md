# Full-address control bridge acceptance

Baseline `76c55726`. New isolated modules connect a full-address AXI32 subset
through a validated page bridge to the guarded real attention core. Old tops,
PE pipeline and production NM37 source/configuration are unchanged.

## Problem addressed

The earlier local mailbox had only an eight-bit offset and no transaction ID.
Simply narrowing a board address would alias unrelated pages, and forwarding W
before validating AW/LEN/WLAST could commit an unintended START before returning
an error. The bridge checks the complete address and transfer attributes, buffers
AW and W independently, and forwards a single legal complete word only after
validation. It retains IDs through B/R backpressure.

Unsupported writes drain exactly AWLEN+1 beats and then return SLVERR, with no
Lite side effects; unsupported reads return ARLEN+1 zero/error beats with the
correct final RLAST. WLAST framing mismatch closes later write admission until
coordinated reset, while allowing the current declared beats to drain. An invalid
master that never supplies those beats can still require coordinated recovery.
The bridge does not guess transaction boundaries from an early/late WLAST.

## Independent root results

Both runs freshly compiled frozen sources, exited zero and passed post-run
source hash verification. Agent diagnostic runs were not used as acceptance.

| Run | Result directory | Result |
|---|---|---|
| Bridge with independent Lite memory model | `/tmp/fsa-control-bridge.CiGJ4X` | 63 writes, 62 reads; 34 valid Lite writes and reads; 441 B-stall and 2,652 R-stall cycles |
| Full-address bridge + guarded real attention | `/tmp/fsa-axi-control-attention.6sIuMJ` | 29 successful KV tiles, 17 final jobs, 6 descriptor/memory fault cases |

The isolated test covers all 16 IDs, AW/W ordering, WSTRB, page-end word 0x90fc,
high-address aliases, size/alignment/burst/lock rejection, error transfers up to
256 beats, early/missing WLAST, extra-beat blocking, downstream Lite error
propagation and reset recovery. It does not cover simultaneous independent
read/write stress; that remains a full-system/interconnect test requirement.

The real-core test sends descriptors to `0x9000 + offset`, rotates IDs and checks
returned IDs/RLAST, using the actual controller, SRAM, PE array and attention
arithmetic. High-address and neighboring-page START writes return errors without
launching work, and an aliased capability read does not return SA01. No direct
descriptor or arithmetic command injection is used. The default page remains a
prototype allocation, not an installed production BAR address.

Real-core success covers 14,592 FP32 values, supported dimensions 16/64/128,
causal/noncausal padded rows, dimension mismatch d64/value16, empty query/KV and
three successive KV tiles. Two failed output jobs account for another 512 values
written before BRESP/BID failure; these are excluded from success counts.
The six fault cases are separate from the rejected control-address probes.

Numerical results are unchanged: C++ rounded-score true-exp maximum mixed error
`2.57985208e-5`, absolute error `2.59773347e-5`. The first 256-value capture agrees
with the PWL/NR oracle exactly; direct FP64 attention maximum absolute/mixed error
is `2.47212203e-5`, under the unchanged 0.002 limit. FP64 coverage remains one
captured d16 tile, not all cases or a full model.

The full test reports 982 control writes and 10,067 reads (the inherited log
labels these AXIL, although the new top's ingress is the explicit AXI32 subset).
Memory traffic is 512 AR, 7,200 R beats, 137 AW/B and 1,888 W beats. Its 81,884
clocks include setup, polling, stalls, resets and multiple fixtures; these are
not hardware execution time or throughput figures.

See [evidence manifest](evidence/control-bridge-checkpoint/manifest.json),
[independent review/contract](control-bridge-contract.md), and
[reproduction](../../prototypes/standard_attention/CONTROL_BRIDGE.md).

## Limits and next integration gate

A bridge framing fault is a control-transport failure; it does not automatically
appear in SA01 STATUS or datapath protocol_error. Host software must handle bus
errors. Datapath busy alone is insufficient to establish reset quiescence because
control requests/responses can still be buffered. Both interfaces require the
coordinated reset contract.

This fixed-width prototype omits production sideband/diplomacy adaptation.
NM37 master/slave nodes, negotiated IDs/widths, HBM/XDMA interconnect, startup/CDC,
legacy/default mode isolation, synthesis and routing still need implementation
and acceptance. No bitstream, 150MHz timing result or real-model execution is
claimed. No push or board programming was performed.
