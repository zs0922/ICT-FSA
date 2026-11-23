# Actual SA01 FPGA attention and pretrained-model bring-up

The operator confirmed programming and exclusive use of `xdma0` at
`0000:18:00.0`. The bit SHA256 is
`91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43`.
The runtime is `/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238` on151;
its source hashes match commit `e1516238`. No automatic programming or reset,
no old source/build/result replacement, and no silent software fallback occurred.

The actual FPGA datapath is the standard-attention bank-swap candidate at150MHz,
APB100MHz,16×16 mesh. It is distinct from the older d16 IFETCH benchmark.
Only attention runs on the FPGA. Projections, RoPE, MLP, normalization and greedy
token selection remain on the CPU. Q/K use FP16, V uses FP32; conversion and
subnormal flushing are explicit. Vendor/production recovery qualifications are
not implied by a successful numerical test.

## Independent attention gate

`board-attention-attempt01` passed all8 cases and24 submitted/completed tiles:
d16/d64/d128 causal17-query prefill tails, one-query/33-KV decode at each dimension,
noncausal5-query/19-KV d64, and empty-KV d128. Downloaded outputs were independently
compared against FP64 scaled true-exp masked softmax attention. Maximum mixed
error `abs(out-ref)/(1+abs(ref))` was **5.5296992683e-6**, below the pre-existing
0.002 limit. Empty-KV output was exactly zero. This is real XDMA execution,
not protocol emulation or a captured-input RTL replay.

## Actual pretrained generation

Prompt: `The capital of France is`; greedy generation:4 tokens; CPU threads:4.
Native tokenizer emits5 prompt tokens for Qwen and6 for DeepSeek (including its
special token). A fresh KV cache starts each trajectory. Both models have28 layers
and head dimension128; Qwen has16 Q/8 KV heads, DeepSeek12 Q/2 KV heads.

| Measurement | Qwen3-0.6B | DeepSeek-R1-Distill-Qwen-1.5B |
|---|---:|---:|
| FPGA layer attention calls per trajectory |112|112|
| Submitted/completed tiles per trajectory |1792/1792|1344/1344|
| Teacher-forced maximum absolute logits difference from native CPU |0.0089011192|0.0186052322|
| Four native/teacher/free tokens agree |Yes|Yes|
| Generated text |` Paris. The capital`|` Paris, the capital`|
| First smoke CPU request seconds |0.814772|1.719518|
| First smoke FPGA free request seconds |4.324576|4.088720|

Each model runs two separate FPGA trajectories: teacher-forced uses the native
CPU context for a same-context logits comparison; free generation feeds its own
chosen tokens back into the model. FPGA outputs therefore participate in subsequent
model computation, unlike captured-QKV replay. Every call has explicit XDMA traces
and matching submitted/completed counts. The saved logits, tokens, counts and
source hashes were independently checked after retrieval from151.

These four-token observations establish limited integration/numerical evidence,
not broad model-quality acceptance. The smoke timings are single samples and are
not a speedup benchmark. The two model times must not be compared as equivalent
models/workloads. DeepSeek emits a generic eager sliding-window warning; the pinned
config has `use_sliding_window=False`; the warning remains in the raw log.

## Evidence and timing boundaries

Raw151 output directories are `board-attention-attempt01`, `board-qwen-attempt01`,
and `board-deepseek-attempt01`, with sibling `.launch.log` files. Tensors and full
logits remain there and in local `/tmp/fsa-board-151-live01`. Compact source-controlled
JSON evidence, raw-file hashes and independent-check results are in
[evidence/board-runtime-151-fpga-smoke](evidence/board-runtime-151-fpga-smoke).

Request timing starts with already-tokenized input and ends at final greedy token
selection; it excludes model loading, tokenization and text decoding. It includes
host model computation plus packing, DMA, descriptor submission, polling and
readback. `control_wait_seconds` includes host polling and scheduling: it is **not**
pure hardware execution. `hardware_execution_seconds` remains null. There is no
new hardware bubble/cycle measurement and no basis for comparing these figures
to the earlier18ms d16 noncausal attention result.

Paired performance measurements are being collected separately, with one session-cold
request,3 warmups per backend, and10 measured pairs with alternating order. Model
and transport stay loaded; KV caches are fresh. Results will retain all samples,
not select the fastest run. CPU FP32 eager versus explicit FPGA mixed precision
is the declared comparison; it is not an identical-arithmetic CPU baseline.
