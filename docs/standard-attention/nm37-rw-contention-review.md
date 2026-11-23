# Real attention with synthetic XDMA-side read/write contention

This extends the accepted read-contention fixture with writes on the XDMA-side input of the actual generated AXI4Xbar. The real attention core, AXI4UserYanker and HBMAXIStartupGate remain in the path. No production RTL or arithmetic pipeline changes are made.

## Test contract

The synthetic XDMA source generates single-beat writes to 0x0f001000 with local IDs cycling 0–15. AW and W are independently held until accepted. The data pattern contains the transaction ID; all 32 byte strobes are enabled. One synthetic write is outstanding at a time. Synthetic reads continue concurrently at the separate 0x0f000000 region.

The behavioral memory endpoint admits one AW ownership record at a time and accepts W only after AW. Every W beat is attributed to that owner, its last marker and byte strobes are checked, and synthetic data is independently verified. Attention output bytes retain the numerical oracle checks. The endpoint emits B only after the final W, preserving the owner ID. Both source response ID and Fragmenter echo are checked. Response and request readiness are periodically stalled.

The endpoint's serialization is a legal AXI slave behavior, not a model of HBM's full outstanding capacity or performance. There is no fabricated write-ID tag on W: ownership follows AW ordering. Both concurrent source-demand and completed-transaction counters are required to be nonzero.

Control still enters the real core directly; generated control Buffer/adapter has separate coverage. The startup gate is enabled by the fixture's initialization signal, not the real HBM APB/PHY startup controller. Source/fixture resets are coordinated. The wrong-BID fault exclusion inherited from the memory-path regression remains explicit; it is not silently counted as passed. Vendor XDMA, PCIe, CDC and real board behavior are not instantiated.

## Accepted result

The complete fixture passed 29 attention tiles, 17 final jobs and 5 error/rejection cases alongside **31,089 synthetic reads and 19,742 synthetic writes**. Simultaneous request demand was observed for 509 read cycles and 613 write cycles. Attention completed 506 AR transactions, 7,136 R beats, 134 AW transactions, 1,856 W beats and 134 B responses. W-before-AW acceptance is zero at the modeled memory boundary by design; this fixture does not claim that coverage.

All numerical thresholds were unchanged and passed. C++ maximum true-exp mixed error was 2.57985208e-5. Independent Python checks on the first 256-value capture found zero mixed error versus the arithmetic oracle and maximum absolute/mixed error 2.4721220255208287e-5 versus FP64 true-exp attention. No Verilator warnings were reported, and source hashes passed. The 83,994 fixture cycles are not performance data. See [evidence manifest](evidence/nm37-rw-contention-checkpoint/manifest.json).

## Reproduction

```bash
bash prototypes/standard_attention/run_nm37_rw_contention.sh "$ELAB_RESULT"
# Use the printed result directory:
"$FSA_CONST_PYTHON" examples/standard_attention/verify_mmio_attention.py "$RW_RESULT"
"$FSA_CONST_PYTHON" examples/standard_attention/verify_attention_readback.py "$RW_RESULT"
```

A fresh directory holds generated wrapper RTL, build/test logs, numerical captures and source hashes. Simulation cycle counts include initialization, register submission/polling, reset and deliberately stalled memory and are not attention latency or LLM throughput.

Remaining acceptance: combined production control/memory top-level operation, true startup/CDC behavior, unexpected-ID recovery, broader outstanding/burst pressure, physical implementation and timing, operator-programmed board tests and real-model inference. This test alone does not authorize a bitstream claim.
