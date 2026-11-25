# Llama finite numerical extension

Model/runtime source: `e8ff17ed`; frozen serial tools `7104ff5e`; unchanged
operator-confirmed standard-attention image. Original source/build/results
remain retained. These are fixed-token numerical trajectories, not repeated
performance or EOS-aware model-quality benchmarks.

| Case | State | Full→prefix tiles per trajectory | Maximum FPGA/CPU logit error |
|---|---|---:|---:|
| 32-input/16-output decode | Independently accepted | 25,088→24,576 | 0.00874329 |
| Fixed-date45-input/16-output chat | Software running | Pending | Pending |
| 256-input/4-output | Queued | Pending | Pending |
| 512-input/4-output | Queued | Pending | Pending |
| 1024-input/4-output | Queued | Pending | Pending |

## 32-input/16-output decode

CPU, protocol emulation and actual FPGA teacher-forced/free trajectories select
identical16 output tokens. Corresponding full/prefix native/teacher/free logits
are bitwise equal. All saved logits are finite and agree with recorded argmax
and same-context maximum error; source hashes checked against `e8ff17ed`.

Each FPGA trajectory has256 layer attention calls. Full25,088 tiles,
205,520,896 upload bytes; prefix24,576 tiles,201,326,592 upload bytes.
Download35,651,584 bytes unchanged. Every submitted tile completes through
actual XDMA transport; no software fallback.

[Independent paired evidence](evidence/llama-extension-decode32-pair01/comparison.json)
contains compressed calls, provenance and summaries plus raw-logit hashes.
Raw tensors remain on151 under
`standard-attention-runtime-e8ff17ed/extension-results-attempt01/`.

The next software case was observed live under parent1318677. Parent/log and
per-case files establish progress; frozen7104ff5e aggregate JSON updates only
after pairs and can retain stale progress labels while running. Its future
progress-record correction is separately committed73774764 and has not been
applied over the running tools. No board reset/programming occurred.
