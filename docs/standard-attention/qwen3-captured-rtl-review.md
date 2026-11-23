# Real Qwen QKV replay and first physical evidence

Fixed Qwen3-0.6B revision and prompt are the same as `pretrained-comparison.md`.
A separate capture run selects the head with largest visible score range in each
of 28 layers after the explicit FP16 QK/FP32 V/FTZ conversion. Earlier layers in
that capture run execute through the CPU true-exp protocol emulator. Each case
has 5 real rows padded to 16, head/value dimension128, causal mask, fresh context.
Maximum observed visible score range: 21.8123226.

The 28 cases ran through the actual packaged RTL (`/tmp/fsa-package-root-01`),
including real PE, sliced QK, PWL64 softmax, FP32 PV, normalization, descriptor
control and simulated AXI memory. This uses the direct packaged core, not vendor
HBM or the full generated crossbar fixture. All 28 jobs pass the existing C++
PWL/FMA/NR oracle tolerances without relaxing thresholds. Worst mixed error
against its true-exp reference: 3.38893771e-5; worst absolute error: 1.14830723e-4.
149,571 simulated cycles are not board performance.

The first output capture independently matches the FP64 attention reference with
max absolute/mixed error 4.68341235e-7. All 2,048 output words match the arithmetic
oracle readback exactly. The initial readback-helper invocation used its default
d16 and rejected the byte length; rerunning with `--value-dim 128` passed. No
numeric tolerance or implementation was changed to address that invocation error.

Coverage is selected heads/short prefill, not full-model RTL execution, all heads,
long contexts, decode, model quality or FPGA acceptance. Captured inputs, logs,
readback and SHA256 manifest: `evidence/qwen3-captured-rtl/`.

```bash
"$MODEL_PYTHON" examples/standard_attention/capture_pretrained_qkv.py \
  --snapshot "$QWEN_SNAPSHOT" --out "$NEW_CAPTURE_DIR"
bash prototypes/standard_attention/run_captured_attention.sh "$PACKAGE" "$NEW_CAPTURE_DIR"
"$FSA_CONST_PYTHON" examples/standard_attention/verify_mmio_attention.py "$RTL_RESULT"
"$FSA_CONST_PYTHON" examples/standard_attention/verify_attention_readback.py "$RTL_RESULT" --value-dim 128
```

## Physical synthesis: functional prototype misses target

The independent standard NM37 candidate completed synthesis (0 errors/0 critical
warnings in synthesis summary) and has entered placement. Whole synthesized
utilization: 435,871 LUTs, 226,122 FFs, 514 DSP blocks, 60 RAMB36. These are
synthesized counts, not routed comparison numbers.

The post-synth report estimates WNS -32.511ns, WHS -0.891ns, WPWS -0.102ns.
Worst setup path is `scores/online/index_reg[0]_rep__7/C` to
`online/weights_reg_0_15_350_350/SP/WE`: 38.773ns estimated data delay,
15.150ns logic and 23.623ns route, 173 logic levels. Requirement6.667ns. This
combinational subtraction → base2 conversion → exponential → accumulation/error
qualification chain is not suitable for 150MHz as currently implemented.
Unplaced route/skew estimates do not establish final frequency; retain full
placement/routing results as baseline. Pulse-width findings also need review.

Next RTL work must stage the online arithmetic and align its controller/valid/
error state, retaining the same numerical operation order and PE depth. Existing
EasyFloat raw FMA/EXP pipeline facilities can be used with explicit latency
contracts. Prove numerical equivalence and repeat captured-input/integrated
regression before a separate fresh physical candidate. Do not relax clock or
numeric constraints to make this prototype appear accepted.
