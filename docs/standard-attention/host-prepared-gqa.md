# Candidate: vector Q/K packing and invocation-local GQA preparation

The expanded baseline continues using the frozen151 runtime at `e1516238`.
This local candidate does not alter RTL, bitstream, MMIO descriptors, task order,
DMA payload lengths, workspace layout or completion checks. It is not deployed
into the running baseline and no board speedup is claimed.

## Changes

- Q/K tile packing uses a reshape/permute to form all16-feature slices at once,
  replacing the Python slice loop and repeated Q reversal. Query reversal,
  positive-zero padding, signed zero and little-endian payload format are retained.
- Grouped attention validates all batch/head inputs before any I/O. Within each
  batch and invocation, shared K tile rows and V payloads are prepared once per
  KV head, then reused across its query heads. Q rows are prepared once per query
  block. No cache survives a call or crosses a batch; mutable model KV tensors
  therefore cannot accidentally reuse prior-call prepared contents.
- Descriptor validation, single-head public validation, poisoning and job limits
  are retained. Shared preparation time is charged to its first consumer; total
  grouped timing still includes it. This reduces host preparation only: K/V are
  still uploaded for each executed head/tile and the model KV cache remains on CPU.

## Software acceptance

All77 standard-attention Python tests pass, including three new tests that:

1. Compare device bytes exactly against the previous slice-loop algorithm across
   d16/d64/d128, tail/empty shapes, noncontiguous tensors and signed zero.
2. Check a two-batch GQA call prepares V once per KV head, compares every uploaded
   Q/K byte with the old algorithm, checks outputs through protocol emulation,
   then mutates K/V and repeats to detect stale caching.
3. Check empty KV and reject a NaN in a late head before any upload.

A local single-thread CPU packing microbenchmark for5×128 Q/K,20×200 timed calls
per version, measured median140.22us before and72.10us after. This is an exploratory
packing-only result with sequential version order, not randomized, not151 board
measurement, not model throughput. Raw samples and test logs are in
[evidence/host-prepared-gqa01](evidence/host-prepared-gqa01).

## Next acceptance

After preserving and reviewing the expanded frozen baseline, stage the candidate
in a separate runtime directory. Run the same independent attention gate, compare
all model outputs and counters, then repeat identical CPU/FPGA workload pairs.
Keep input/model/environment/bitstream fixed and retain both runtimes. Do not run
candidate board work concurrently with the baseline, and do not infer hardware
bubble reduction from faster Python packing.
