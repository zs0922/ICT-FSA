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

## Completed paired performance measurements

Each model completed1 session-cold request and3 warmups per backend, then10
measured pairs in alternating order (28 requests/model total). No concurrent
model/board job was launched. CPU: dual Xeon Silver4109T,32 logical CPUs,
4 Torch threads. Before/after load and memory snapshots are retained. No CPU
pinning, governor/NUMA isolation or continuous host-utilization trace was used;
these are controlled-protocol observations on this host, not a universal speed claim.

| Measured metric | Qwen CPU | Qwen FPGA attention | DeepSeek CPU | DeepSeek FPGA attention |
|---|---:|---:|---:|---:|
| 4-token request median, seconds |0.766811|3.074936|1.301114|3.193732|
| Request min–max, seconds |0.711618–0.860261|2.976869–3.421514|1.291884–1.463102|2.959128–3.605480|
| TTFT median, seconds |0.270746|0.863060|0.500973|0.972316|
| Pooled inter-token median, seconds |0.160480|0.740545|0.265436|0.711783|
| Throughput,40 tokens / sum of10 request times, tokens/s |5.275657|1.274132|2.988264|1.225591|

CPU-time/FPGA-time ratios using medians are0.2494 for Qwen and0.4074 for DeepSeek:
**the FPGA-backed whole model is slower in this short-prompt experiment**.
Throughput here counts generated tokens over the complete request window,
including prefill, not FLOP/s or pure decode throughput. All28 requests per model
produce the same four token IDs. FPGA calls complete25088 Qwen tiles and18816
DeepSeek tiles across each14-request cold/warm/measured set. Additional
teacher/free trajectories after the paired protocol are preserved separately.
The source hashes, saved logits, sample ordering, tokens and per-call completion
counts were independently audited. Exact JSON, compressed full raw sample streams,
provenance, launch/host logs and hashes are in
[evidence/board-runtime-151-fpga-paired](evidence/board-runtime-151-fpga-paired).
On151 outputs are `board-qwen3-paired-attempt01` and
`board-deepseek-qwen-paired-attempt01` under the runtime directory.

## Measured bottlenecks and next optimization

Per-request sums over all heads, then median over10 FPGA samples:

| Host-visible attention stage, seconds | Qwen | DeepSeek |
|---|---:|---:|
| Input validation/padding/packing |0.998520|0.767480|
| Upload |0.129871|0.094832|
| Descriptor/control submission |0.379749|0.302885|
| Polling/completion wait |0.325562|0.244222|
| Readback/unpack |0.126028|0.095008|
| Attention head total |2.097910|1.612981|

Medians of components do not necessarily sum to the median total. Grouped-adapter
validation/conversion and other model work also lie outside these head stage sums.
The time distribution and code inspection suggest these concrete next experiments:

1. Replace the Python slice loop in Q/K packing with an equivalent reshape/permute;
   preserve exact byte layout and full input validation before any DMA. Avoid
   repeating finite/subnormal validation for the same grouped inputs.
2. Pack shared GQA K/V once per KV head rather than once per query head. In this
   implementation Qwen repeats each KV head twice; DeepSeek repeats it six times.
   Use invocation-scoped reuse to avoid stale caches when model KV tensors change.
3. Measure descriptor/MMIO costs separately before introducing a packed descriptor
   submission path. Do not remove capability, ownership or completion checks to
   improve timing. Descriptor batching/resident KV need separate ABI/RTL validation.
4. Add longer-prompt and longer-generation tests; a5/6-token prompt cannot predict
   seq1024 performance. First preserve this correctness baseline and compare every
   change against saved outputs, complete call counts and paired wall-clock data.

The eight-case numerical gate and the two four-token model smoke checks pass;
production recovery, broad context/model quality, Llama access and a full
performance-optimization acceptance remain open. The current bitstream has not
been changed during these experiments.
