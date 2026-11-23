# NM37 standard-attention source integration acceptance

This checkpoint connects the standard-attention core to a new, explicit `StandardAttentionNM37Config`. The existing `EmptyNM37Config` remains the default. This is source/elaboration and simulated-core acceptance, not an implemented FPGA release.

## Follow-up correction

The initial elaboration-only checkpoint missed a missing control write-response path: the Fragmenter expects `AXI4FragLast` echo metadata, while the scalar SA01 adapter zero-initialized response metadata. The generated Fragmenter dropped all B responses. That checkpoint must not be used as a working board image. The standard configuration now removes the unnecessary Fragmenter from the single-word XDMA Lite control path, retaining AXI4Buffer. Legacy configuration is unchanged. See [control-path acceptance](nm37-control-path-review.md).

## Changes and defect caught

`AXI4StandardAttention` connects the packaged `axi_control_attention` core to the existing NM37 control path and shared HBM crossbar. `StandardAttentionBlackBox` checks package metadata and the RTL SHA256 before admitting it. Packaging namespaces internal modules to avoid collisions with Chipyard modules and removes the unused generated carrier module.

A narrow Diplomacy control address set initially negotiated only 16 address bits at XDMA. This would discard upper address bits before the bridge could reject aliases. The final node advertises the full 32-bit range; the bridge performs full-address decoding and accepts only 0x9000–0x90ff. Local memory IDs remain two bits; the generated shared crossbar output uses five bits. Actual vendor IP compatibility still requires implementation acceptance.

## Root acceptance results

| Check | Observed result |
|---|---|
| Fresh package from current Scala/SV | Compile, generation, namespacing, lint and source hash checks passed |
| NM37 baseline/current legacy/standard elaboration | All three compile and lower to RTL |
| Legacy comparison against `0214d40b` | 95 SV files match after comment/whitespace normalization; only `ClockSinkDomain.sv` requires whole structural-item order normalization |
| Standard instantiated hierarchy | One new core, one SystolicArray, 256 PEs; no legacy FSA array |
| Missing or modified RTL package | Both rejected with explicit errors |
| Packaged core runtime | 29 tiles, 17 final jobs, 6 rejects; read/write backpressure and fault regressions passed |
| Independent FP64 reference | First captured tile: 256 outputs, max absolute/mixed error 2.4721220255208287e-5, below 0.002 |

The runtime exercised 512 AR transactions, 7,200 R beats, 137 AW transactions and 1,888 W beats. Its 81,884 cycles include test setup, polling, stalls and resets and are **not** an attention latency benchmark. The independent Python reference covers the first captured successful d=16 noncausal tile; it does not establish every supported shape's numerical bound.

The legacy comparison checks generated structure, not formal equivalence or identical physical results. It permits only complete structural-item reordering in `ClockSinkDomain.sv`, with no procedural blocks; all other files use strict normalized text equality.

## Reproduction and evidence

Follow [NM37 integration commands](../../prototypes/standard_attention/NM37_INTEGRATION.md). This experimental flow uses a recorded bootstrap dependency JAR and local compiler caches; it is not yet a clean-server installer. Full generated outputs remain in the paths recorded in the [evidence manifest](evidence/nm37-integration-checkpoint/manifest.json). The archive contains source/tool hashes, package metadata, generation logs, structural review, rejection logs and numerical captures. Large generated RTL and compiler outputs are represented by hashes rather than duplicated here.

Accepted bundle SHA256: `959152d363a495795aba7bd6a935925cb038e7ecd6227952adcd551f3c1d229b`.

## Remaining acceptance

1. Simulate the actual elaborated control buffer/fragmenter and shared memory crossbar, checking ID routing, errors, reset/startup, and XDMA/attention contention.
2. Run Vivado synthesis and complete placement/routing; inspect resource growth, constraints, CDC and actual timing before exporting a new bitstream.
3. Validate SA01 host discovery and attention numerics on the board, then integrate the intended model. The old instruction-based Python API cannot drive this new interface.

No new bitstream, board performance or pretrained-model inference result is claimed. Nothing was pushed or programmed.
