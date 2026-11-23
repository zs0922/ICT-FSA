# Controller → scratchpad → dot-score integration review

Review baseline: `189a64c6`. This records source-derived requirements for the next prototype; it is **not** evidence of a completed integrated test or standard attention implementation. Prototype acceptance evidence must state separately which checks were actually run.

## Production path and orientation

The source chain in `generators/fsa/src/main/scala/fsa/FSA.scala` is `MatrixEngineController.sp_read` → `BankedSRAM.fullRead` → one-cycle synchronous data/`RegNext` metadata → `InputDelayer` → `ShiftRegister(spadLatency - 1)` → `SystolicArray.pe_data`. A150 uses `peLatency=1`, so `InputDelayer.rowStride=2`, and `spadLatency=2`, adding one register after the delayer. The controller itself uniformly pipes SRAM requests, PE controls, CMP controls and semaphore releases by one cycle. Test timing must distinguish instruction-acceptance edge, FSM plan cycle, and externally observed piped outputs.

The existing Python instruction encoder (`kernel.py`) supplies:

| Operation | revInput | revOutput | delayOutput |
|---|---:|---:|---:|
| LOAD_STATIONARY (Q) | false | false | false |
| ATTN_SCORE (K, upward dot wave) | true | true | true |

`InputDelayer` reverses the input vector first, applies delays to that vector, and then reverses the output vector. Therefore K data at physical row `r` is delayed by `2*(R-1-r)`, with net identity element order; this is not a `2*r` delay. Its delay/reverse-output controls retain their last valid value while the SRAM request is idle, because delayed wavefronts still drain. Do not force flags to zero on invalid cycles instead of reproducing this hold behavior.

Stationary data naturally shifts horizontally: source input order must match production row packing and expected query-lane order. Distinct Q/K vectors and both SRAM banks should be tested; all-ones input cannot expose permutations.

## Banked SRAM requirements

`BankedSRAM.scala` uses Chisel `SRAM`, one read and one write port per subbank. Full-row reads have priority over narrow reads; writes similarly prioritize full-row over narrow writes. Bank selection uses low row-address bits, and read bank/subbank indices are registered to select synchronous data. The memory array address remains the whole row address; a prototype must not silently reinterpret it as `addr / bankCount`.

For a 16-element FP16 row and `beatBytes=8`, each row contains four narrow write subbanks. Drive each narrow write using its actual ready/valid handshake, and test all four indices. Match the production `nBanks` and width. Initial SRAM contents are not defined: explicitly initialize every addressed Q/K element; do not depend on reset clearing SRAM.

Standalone Chisel/CIRCT emission is expected to lower `SRAM` to simulation memory RTL. Confirm the actual generated memory modules and include all emitted `.sv` files; do not replace `BankedSRAM` with a C++ array or unstated behavioral stub. The production FPGA build's macro-replacement transforms are a separate build flow. Current standalone compilation needs current `FSA.scala` (parameters/base classes), controller, `ExecutionPlan`, `ControlGen`, `BankedSRAM`, `InputDelayer`, instruction bundles, utils/Ehr, semaphore bundle, arithmetic and mesh sources. The cached generator JAR can supply external dependencies, but classes under review must resolve to freshly compiled classes.

## Retirement has three different meanings

1. **Scratchpad ownership release:** `LoadStationary` releases at plan cycle `C-1`, the last SRAM request, and sets conflict-free there. Existing score likewise releases at last K read `R-1`. This can permit reuse of SRAM after its read, while old data is still in the delayer/array. It does not mean the dot result is ready.
2. **Controller busy/conflict-free:** `computeMaxCycle` is calculated from SRAM/CMP descriptors and PE-control ranges. It does not automatically include downstream aligned score delivery, capture buffering, or FP32 slice-adder completion. Two controller FSMs may overlap instructions unless `waitPrevAcc`/conservative scheduling prevent it. `waitPrevAcc` serializes controller busy only, not an external capture engine.
3. **Score completion:** the aligned final score beat must be captured, and all pending cross-slice additions must retire, before the tile may be consumed or its score storage reused. Use capture reservation/ready/done, not semaphore release or controller busy, as this criterion.

For a dot-only plan, reserve space for the whole non-stallable 16-beat wave before issuing it. The old fixed-cycle controller cannot react to capture backpressure after launch. A conservative prototype may serialize launches until capture readiness; later overlap must prove ownership and all physical control conflicts.

`ExecutionPlan.useAccTimer` requires release/conflict cycles to fall within an existing compute/accumulate window. A proposed late conflict-free cycle must extend the window explicitly, rather than only assigning a larger conflict-free number. Conversely extending controller busy alone still cannot predict variable-latency adder backpressure.

## Required checks for this checkpoint

- Check instruction fire and full-read count/address progression, with both nonzero base addresses and non-unit or negative legal strides.
- Check emitted load/K flag patterns and no unwanted CMP/accumulator operations in dot-only mode.
- Check semaphore id/value and exact single release per command, distinguishing it from score completion.
- Exercise sequential independent commands and both alternating controller FSMs. Any intentionally prohibited overlap must be documented.
- Compare raw and aligned valid/data before the capture unit, then final accumulated score output, using the established per-slice FP16-input/FP32-FMA reduction order and sequential FP32 inter-slice additions.
- Cover all four narrow write subbanks, both bank selects, d16/d64/d128, stale-state recovery, output backpressure, and real addition request/response stalls.
- Check reset/drain of unreset mesh links, SRAM initialization, and no false score capture from load traffic. Resetting SRAM is not assumed.
- Record source hashes, class origins, emitted memory RTL, runner exit code, and tests actually completed. No new bitstream or model execution follows merely from this prototype passing.

## Initial prototype implementation review (before test acceptance)

`GenerateControllerScore.scala` adds a prototype-only function 31 alongside the default plans. It issues only LOAD_STATIONARY or dot-only controls, uses `waitPrevAcc=true`, additionally blocks commands while controller busy, and asserts that constant reads/CMP/accumulator controls never fire. Dot `conflictFree=computeMaxCycle-1` remains within the controller window; the SystemVerilog wrapper separately reserves capture credit before dot issue and holds `wave_pending` through all 16 aligned beats. Its tile remains busy until the final output handshake, rather than equating controller idle to completion. This addresses the critical fixed-schedule versus variable capture-drain boundary.

The current prototype simplifies host ingress to full-row preload into a 512-row, two-bank SRAM. It therefore exercises the real banked synchronous read path and delayer, but **does not cover production DMA/narrow write assembly or original scratchpad depth**. Commands have fixed stride 1; non-unit/negative strides remain a future test. As initially inspected, instruction header releaseValid is zero, so the existing semaphore release logic is compiled but its behavior is not exercised; this must not be counted as a semaphore test. These are explicit coverage limits, not evidence that the legacy logic is faulty.

The checklist above is the eventual integrated-path acceptance target. This checkpoint can establish controller/read/delayer/dot/capture correctness without claiming that every listed production frontend or scheduling feature is complete.

### C++ checker review

The implemented checker independently predicts each SRAM request/address, the synchronous SRAM data one cycle later, each row's PE control/data wave, raw score tokens, aligned tokens, and final FP32 slice sum. Its schedule expectation is anchored to the accepted command (`readBase=acceptCycle+2`), rather than learned from observed output. It exercises seven tiles with d16/d64/d128 and repeated A/B/A data, preloads all touched rows, and blocks real-adder responses on the final slice for 80 cycles while probing task/write/command admission. This explicitly checks that controller idle does not prematurely retire the externally owned tile.

Review limitations: preload uses full-row writes; stride is +1; only startup reset plus 96 invalid flush cycles is in this test; no pending-reset test, semaphore-acquire frontend, DMA, default-plan regression, or full attention. Per-row distinct data tests reversal/alignment indirectly. The underlying SRAM bank and four-subbank read arrangement is real, but narrow-write subbank handshake is not covered.

Run Verilator with `--assert`: otherwise the Chisel assertions for forbidden CMP/accumulator/constant activity are not active. Source inspection of an assertion is not a test result. Final measured counts and runner status belong in the root acceptance report after the frozen run completes.

### Generated RTL inspection

The root run `/tmp/fsa-controller-score.vyGDJg` emitted `ControllerScoreParts.sv`. Inspection found eight instances of `banks_subBanks_sram_mem_512x64` (two banks × four 64-bit subbanks), each with actual `reg [63:0] Memory[0:511]`, registered read address/enable, and synchronous writes. Thus this run uses generated SRAM RTL, not a C++ response replacement or vendor black-box stub. Its `generate.log` records controller, SRAM, delayer, mesh and arithmetic classes loading from the freshly compiled `classes/` directory. The frozen runner currently includes `verilator --assert`; the earlier missing-flag review item is resolved. This confirms build structure, not numerical test completion by itself.
