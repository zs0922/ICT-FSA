# Real attention with concurrent XDMA-side reads

The fixture connects the real packaged attention core and the generated NM37 AXI4Xbar, AXI4UserYanker and HBMAXIStartupGate, as in the idle-XDMA memory-path regression. It additionally drives synthetic single-beat reads on the XDMA-side xbar input. This represents traffic at the post-Fragmenter XDMA boundary; it does not instantiate the vendor XDMA or its clock converters.

## Coverage and checks

Synthetic reads repeatedly cycle local IDs 0–15 at address 0x0f000000, with one outstanding request. Their data pattern, response code, last flag, ID and saved Fragmenter echo are checked on return. Readiness is periodically stalled. The attention side retains two read owners and its full numerical workload, including d16/d64/d128, masks, continuation tiles and output writes.

A memory-side fixture selects between attention and synthetic read responses, holding its selection under backpressure. Attention requests retain merged IDs 16/17; synthetic traffic retains 0–15. The existing numerical oracle observes only attention transactions, while independent fixture assertions check synthetic transactions. Outbound attention ID prefixes are asserted before restoring local IDs for the oracle. A completion counter and simultaneous AR-demand counter must both be nonzero; mere presence of a second master is not considered contention evidence.

This tests read competition while real attention also writes its output. It does **not** inject competing XDMA writes, arbitrary multiple outstanding XDMA requests, or vendor PCIe/DMA behavior. Synthetic traffic is coordinated with fixture/fabric resets, not treated as real HBM traffic that can be cancelled by resetting only the core. The startup gate remains enabled by core initialization in the fixture; true APB/PHY startup sequencing is still separate.

The inherited wrong-BID injection remains excluded on the memory-chain path, as documented in `nm37-memory-path-review.md`; it remains present in direct-core tests. No fallback or altered numerical threshold is introduced.

## Accepted result

The concurrent run passed 29 attention tiles, 17 final jobs and 5 error/rejection cases while completing **30,773 synthetic XDMA-side reads**. Both sources demanded AR simultaneously for **475 cycles**. Attention completed 506 AR transactions, 7,136 R beats, 134 AW transactions, 1,856 W beats and 134 B responses. All synthetic data/ID/echo assertions passed.

The existing numerical threshold passed unchanged: C++ true-exp maximum mixed error 2.57985208e-5. Python independently checked the first captured 256 values: zero mixed error versus the arithmetic oracle and maximum absolute/mixed error 2.4721220255208287e-5 versus FP64 true-exp attention. Source hashes passed and the accepted build had no Verilator warnings. The 83,133 fixture cycles include setup, polling and stalls and are not a latency benchmark.

See [evidence manifest](evidence/nm37-read-contention-checkpoint/manifest.json).

## Reproduction

```bash
bash prototypes/standard_attention/run_nm37_read_contention.sh "$ELAB_RESULT"
# Use the printed result directory:
"$FSA_CONST_PYTHON" examples/standard_attention/verify_mmio_attention.py "$CONTENTION_RESULT"
"$FSA_CONST_PYTHON" examples/standard_attention/verify_attention_readback.py "$CONTENTION_RESULT"
```

The first attempt `/tmp/fsa-nm37-read-contention.Op0c1I` stopped on a Verilator combinational-dependency warning in the test fixture. Moving the ready assignment out of the shared combinational block removed that dependency; no warning suppression or production RTL edit was used. Failed output is retained.

This is simulated correctness evidence, not HBM bandwidth, board latency, LLM throughput or bitstream acceptance. Competing writes, complete control/memory top-level wiring, startup/CDC, routed timing, board tests and real-model inference remain pending.
