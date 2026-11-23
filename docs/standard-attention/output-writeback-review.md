# Isolated output writeback acceptance

Baseline: `d3cb46ce`. Local development only; no push or FPGA programming.

The next production integration requires an output path whose completion includes
memory write acknowledgements. This checkpoint implements and independently tests
that transport component. It does not yet connect the attention stream to memory.
Legacy production RTL, PE pipeline, board builds and results remain unchanged.

## Independent frozen-source acceptance

Root rebuilt current Scala sources, generated RTL and C++ test in
`/tmp/fsa-attention-output-write.Zx6RJE`. Exit status was zero and all post-run
source hashes matched. A separate agent diagnostic run also passed. The root run
is archived in [the manifest](evidence/output-writeback-checkpoint/manifest.json).

| Check | Observed result |
|---|---|
| Successful writer tasks, dimensions 16/64/128 | 20 |
| FP32 words / bursts, including failed-task traffic | 23,680 / 199 |
| Rejected descriptor/index/response cases | 12 |
| AW/W backpressure observations | 2,396 |
| Python layout tests | 2 passed |
| Actual AXI W bytes decoded by Python | 256 FP32 values exactly match independent query/feature formula |

The RTL test deliberately delays AW until W finishes, delays W after AW, and
delays B after both. Coverage assertions require these events to occur. It also
checks 16-beat limits, 4KiB splits, exact legal inclusive maximum address,
overflow, alignment, full-tile buffering, descriptor mutation after acceptance,
input indices and first/middle/final burst B failures. It checks held AW/W data
stability and prohibits `done` before the final successful B handshake. Reset
recovery is tested only with a quiescent bus; missing responses can still hang.
Fixture cycles (9,155) are not performance measurements.

## Review findings and limits

- The final compute beat and the last memory acknowledgement are different
  completion events. Future integration must retain both and combine all errors.
- `out_keep` is accumulated valid-key-row information, not AXI byte strobes.
  The normalizer supplies +0 for invalid rows; all 16 rows retain their positions.
- A failed B response may follow successful earlier writes. No rollback exists;
  the host must discard the entire destination after any job error.
- This writer has no abort input. A missing/failed producer may leave collection
  pending; recovery is coordinated. A later compute failure must not withdraw
  AW/W transactions already asserted.
- Python `completed=True` is a caller contract, not hardware completion proof.
  Actual board completion/identity checks remain future endpoint work.

See [contract](output-writeback-contract.md) and
[commands](../../prototypes/standard_attention/OUTPUT_WRITEBACK.md).
Next connect real normalized outputs to this writer, check memory results against
the numerical oracle, and verify combined completion/error handling. Then add
production descriptors, allocated-span checks and shared AXI wiring. This
standalone result does not close those gates or justify generating a bitstream.
