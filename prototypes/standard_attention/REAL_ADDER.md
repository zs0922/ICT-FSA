# Real EasyFloat arithmetic integration prototype

Run from the repository root:

```bash
bash prototypes/standard_attention/run_real_adder.sh
```

The runner generates an isolated `/tmp/fsa-real-adder.*` directory. It recompiles
**all current EasyFloat Scala sources**, including FMA, RawFloat, Rounding and
ShiftRightJam, using Scala 2.13.16 and Chisel plugin 6.7.0. Compiled classes precede
the tool-bootstrap JAR; generation rejects an FMA class loaded from a JAR and logs
its actual code origin. The default bootstrap JAR is the preserved A150 IFETCH
build `/home/zhangsi/tmp/FSA-m1/inst-fetch-resetfix02/generator.jar`, SHA256
`217d1b78223a8ec99eeacf55bd0e911c2f9c1a06f3542f85824cbfc22bedf99b`.
It supplies compiler/runtime dependencies, not the arithmetic source of record.
`FSA_TOOL_JAR`, `FSA_MAVEN_CACHE`, `CHISEL_FIRTOOL_PATH` can override local tools.
No downloads, device access, source-tree build output or bitstream changes occur.
Tool versions, source and compiler hashes, generation/build logs and test output
are preserved in the result directory.

`real_score_capture.sv` connects the unchanged banked capture to 16 real generated
EasyFloat FMA instances configured as IEEE FP32 `old * 1.0 + new`, RNE. Each lane
has one elastic result register. Held arithmetic results are committed only on
handshake; reset clears every valid bit along with capture state. Request and
response enable inputs introduce independent per-lane stalls for verification.
This is an unpipelined arithmetic prototype plus a result register, not a timed
production datapath. Production PE pipeline depth is unchanged.

The C++ test computes an independent binary32 RNE scoreboard, but **does not feed
arithmetic responses into the RTL**. Twenty-five complete 1/4/8-slice tiles check
6400 output words and 20480 actual RTL additions, including bounded random finite
normal inputs (biased exponents 110..140), exact cancellation, half-ULP ties,
continuous 16-beat wavefronts, initially stalled arithmetic, independent lane
stalls, output backpressure and pending-result reset/reuse. An aborted reset
fixture has additional arithmetic handshakes outside these completed-tile counts.

This restricted numerical domain avoids overflow, subnormal input/output and
underflow; the test is not a universal IEEE/EasyFloat equivalence proof. In
particular, EasyFloat flushes subnormal inputs, so unrestricted host float is NOT
a valid special-value oracle. NaN/Inf, signed-zero combinations, FTZ and overflow
coverage against PyEasyFloat remains future work. No production array connection,
softmax integration, FPGA place/route, throughput or resource result is implied.

Observed final result: `PASS: 6400 banked words, 20480 adds, 14868 cycles`.
Local tools: OpenJDK 21.0.13.1, Verilator 5.020, g++ 13.3.0, firtool 1.75.0.
