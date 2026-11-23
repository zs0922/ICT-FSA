# Generated NM37 shared-memory crossbar regression

This test instantiates the actual `AXI4Xbar` emitted by the corrected standard NM37 elaboration. It uses synthetic attention/XDMA request sources and a synthetic slave. It is not a replacement crossbar model and does not establish complete core-to-HBM operation.

## Checked behavior

- Both masters request concurrently. Port 0 is the XDMA-side path (four-bit local ID); port 1 is the standard-attention memory adapter (two-bit local ID), confirmed in generated `ClockSinkDomain.sv`.
- Across 64 rounds, each master issues a read and write burst of 1–4 beats. All local IDs are exercised: XDMA 0–15, attention 0–3. The latter includes allocation-level fault IDs beyond the real core's normal read IDs 0/1 and write ID0.
- The memory side sees XDMA IDs 0–15 and attention IDs 16–19. Returned IDs select the correct source and restore local ID bits.
- Each write beat and byte strobe is checked against the accepted AW ownership order. Read data, RLAST, IDs and response codes are checked independently at both sources.
- Read and write responses are selected from the back of queued transactions, reversing the two owners when both are queued. This does not test arbitrary same-ID reordering, which AXI does not permit.
- Request acceptance and response readiness are periodically stalled. SLVERR is injected in selected read/write rounds and must propagate unchanged. XDMA Fragmenter echo metadata is also checked at its source.
- After round 31, an extra AW is accepted without W, then the xbar and synthetic slave are reset together. Subsequent rounds must succeed without stale write ownership. This is **coordinated reset**, not evidence that a local reset can cancel real HBM transactions.

The successful test covers 128 reads and 128 completed writes, 320 R beats, 320 W beats, plus one intentionally abandoned AW in the coordinated-reset case. No attention computation or real DMA transfer is performed. Fixture cycle counts are not performance measurements.

Accepted result: [evidence manifest](evidence/nm37-xbar-checkpoint/manifest.json). Input source hashes passed before/after execution. The fixture recorded 192 stalled R cycles and 192 stalled B cycles; both-master AR contention occurred for 128 cycles.

## Reproduction

Use the fresh standard elaboration output from `NM37_INTEGRATION.md`:

```bash
bash prototypes/standard_attention/run_nm37_xbar.sh "$ELAB_RESULT"
```

The runner requires the strengthened structural audit, builds with Verilator assertions, and checks input source hashes after simulation. Every run uses a new output directory.

## Remaining work

Connect the real attention core through this crossbar, the actual memory-side metadata adapter/startup gate, and a responding memory model while XDMA traffic competes. Check complete numerical results and long-running prefill/decode schedules. Vendor clock converters, live reset recovery, CDC, implementation/timing, board tests and real-model inference are still outstanding. The test does not justify exporting a new bitstream or claiming HBM bandwidth or LLM throughput.
