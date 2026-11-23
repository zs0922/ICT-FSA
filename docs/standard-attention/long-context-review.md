# 1024-KV-token RTL recurrence acceptance

The combined arithmetic package (`69f22db7cc836022675a2ea7b1234e100a95ce1af09cbb941701472781e21ae5`)
passes two synthetic causal tasks with d128 on the physical 16x16 array:

- Prefill tail: absolute query rows 1008..1023, KV positions 0..1023.
- Decode: one valid query at absolute position 1023, KV positions 0..1023.

Each task submits 64 sixteen-key blocks through the real 26-word SA01
START/STATUS/ACK interface, preserving query operands across all blocks.
Only the first block is fresh and only the last block permits output writeback.
The second task starts after successful completion/ACK without reset. Each block
still receives delayed/reordered behavioral AXI responses and write backpressure
from the shared fixture. This is full-core RTL, not the Python protocol emulator.

All 128 tile completions and two final writeback tasks pass. Maximum final output
mixed error and absolute error are both 4.90143848e-7. Existing independent
FP32-fma/PWL/NR oracle checks and true-exp tolerance 0.002 are unchanged. The
true-exp comparison uses the fixture's finalized FP32 scores; it is not a fresh
FP64 dot-product reference for the whole sequence. Execution takes 1757314
simulation cycles for this driver/workload; no FPGA execution-time claim.

Result `/tmp/fsa-long-attention.vqRwY8` completed with exit 0 and post-run source
hash verification. Evidence: `evidence/long-context-rtl`.

```bash
bash prototypes/standard_attention/run_long_attention.sh /path/to/verified/package
```

This does not test all 64 query blocks of a complete 1024-token prefill, all model
heads/layers, or generation with RTL outputs feeding the next model layer.
Those remain distinct model/board acceptance requirements. Until final-block
writeback, the log's cumulative output error is still zero/unupdated; that is
not evidence of exact intermediate arithmetic. Likewise, the reused fixture's
first-tile metadata and final-task output describe different scopes: do not run
the single-tile Python reference script on these diagnostic files.
