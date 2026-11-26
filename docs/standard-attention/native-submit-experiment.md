# Native checked shadow submission experiment

Candidate moves only the26 ordered write/readback pairs into a CPython extension.
Python still performs idle checks, sets inflight before START, checks submitted
job/state, polls completion and ACKs. No protocol/readback is removed. The helper
holds the GIL and checks Python signals before each word and after the loop;
write failures/interruption poison transport/port. No retry/reset/fallback.

This first stage supports little-endian x86_64 only and uses the existing device
mapping. Volatile32-bit stores/loads retain each write/readback pair. Physical
SIGBUS or uncatchable termination is not contained. The helper cannot reduce
PCIe transaction count or avoid readback latency; benefit must be measured.

Build with the exact runtime interpreter into a new directory:

```bash
"$PY" examples/standard_attention/build_native_shadow.py --out "$WORK/native-build01"
```

The build JSON records source, binary hash, compiler command and Python version.
Pass its exact binary path to run_pretrained_fpga.py with
`--native-shadow-library /absolute/path/_sa01_native.cpython-313-x86_64-linux-gnu.so`.
Omit the flag for the same-source Python control. Never replace frozen source
or old results. The default path remains Python. Model provenance records the
opt-in library binary and helper source hashes.

Initial full host suite:130 tests pass in14.780s. New tests compile/load actual C
and verify26 stores/bounds in host memory, protocol START placement and partial
batch RuntimeError/KeyboardInterrupt/SystemExit containment. Host memory is not
an AXI device and these checks do not certify physical readback error behavior.
No performance benefit or actual FPGA candidate acceptance is claimed yet.

Next gates: isolated target build and short real-model same-bit numerical test;
then same-source repeated Python/native comparison. Preserve10 measurements,
3warmups and cold records, actual counts and logits. Extend output lengths to
32/128 to measure sustained decode separately from TTFT. Stop on any failure.

## Actual short-model gate and repeated matrix

Source75b493ed is frozen separately on151 at
`/home/zhangsi/ICT-FSA/standard-attention-native-75b493ed`.
Same-boot/device/image preflight passed. Same-source Python/native Llama6→4
prefix trajectories now pass independent source/helper binary/raw-logit/traffic
review. Corresponding native CPU, teacher-forced and free logits are bitwise
equal across modes; all four tokens match, maxCPU/FPGA logit error0.00521660.
Each trajectory completes64 attention calls/2048tiles, upload16,777,216bytes,
download8,388,608bytes. [Evidence](evidence/native-shadow-smoke01/review.json).
No short-run performance claim is made.

Frozen serial driver PID1542759 now executes same-source Python/native paired
workloads32→4,128→4,128→32,128→128. Every mode retains cold+3warm+10 measured
CPU/FPGA pairs and final trajectories. Driver checks actual traffic/token/raw
logit agreement before the next workload, and preserves failures without retry.
Mode order alternates by workload; CPU execution order alternates within each
run. This reduces neither session drift to zero nor the need for independent
measurement review. Long decode is fixed-count numerical/performance coverage,
not EOS-aware quality testing. Report is `native-matrix01.json`, log is
`native-matrix-driver01.log` in that new runtime. The archived driver specifies
all commands. No comparison is accepted until actual outputs are reviewed.

## Completed matrix

All four pairs completed and passed independent saved-result review. See [2026-11-26 results](native-submit-results-20261126.md) for token throughput, timing decomposition, CPU comparison and limitations. Native remains opt-in.
