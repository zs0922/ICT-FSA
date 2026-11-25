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
