# Llama Instruct repeated performance acceptance

Host source `e8ff17ed`, pinned Instruct revision
`9213176726f574b556790deb65791e0c5aa438b6`; unchanged operator-confirmed standard
attention image on151 xdma0/18:00.0. CPU eager FP32 versus explicit FPGA mixed
precision,4 CPU threads, batch1,16-layer32-Q/8-KV-head model, d64.

Every mode uses one session-cold pair,3 warmup pairs,10 measured CPU/FPGA pairs
in alternating within-pair order, then saved native/teacher-forced/free logits.
Input tokenization and model loading are outside timing. Request starts with
tokenized input and ends at final greedy token selection; TTFT, ITL, TPOT and
request latency are distinct. Four fixed output tokens are a short trajectory,
not an EOS-aware serving or language-quality benchmark.

## Completed32-input/4-output pair

| Mode | Backend | Request P50 s | TTFT P50 s | Generated tokens/s |
|---|---|---:|---:|---:|
| Full | CPU | 2.866438 | 2.026169 | 1.394160 |
| Full | FPGA attention + host model | 7.367393 | 3.453697 | 0.527571 |
| Prefix | CPU | 2.934364 | 2.047863 | 1.360057 |
| Prefix | FPGA attention + host model | 7.246200 | 3.232222 | 0.553190 |

Each mode's rate is40 generated tokens divided by total measured request time,
not four divided by median latency. Request median ratio full/prefix1.016725;
TTFT ratio1.068521; throughput ratio1.048559. CPU request median ratio0.976851
(full/prefix). Sequential host/session drift remains: the1.7% request-ratio
improvement is not evidence of a robust small-workload speedup. FPGA remains
slower than CPU in both modes; retain prefix opt-in, no default change from this
case. Ten samples/backend do not establish reliable tail-SLA percentiles.

All20 measured CPU/FPGA pairs select identical tokens. Every protocol row has
finite positive timings and correct boundary sums,64 actual XDMA layer calls
and exact schedule-specific tiles/bytes. Full6656→prefix6144 tiles; per-trajectory
upload54,525,952→50,331,648 bytes, download10,485,760 bytes unchanged.
All saved full/prefix native/teacher/free corresponding logits are bitwise equal;
maximum same-context FPGA/CPU logit difference0.00657845.

Independent local review checked both source hashes against `e8ff17ed`, saved
logits and reported metrics, all28 samples/mode, token and call/traffic accounting.
[Paired report](evidence/llama-benchmark32-pair01/comparison.json);
[full-mode raw evidence](evidence/llama-benchmark32-full01/SHA256SUMS);
[prefix raw evidence](evidence/llama-benchmark32-pair01/SHA256SUMS). Raw tensors
remain on151 under `standard-attention-runtime-e8ff17ed` and are hash-indexed.
No hardware cycle or bubble measurement is available. Control wait includes
host polling and latency and must not be reported as pure hardware time.

## Completed128-input/4-output pair

The full-grid run completed all28 protocol samples and final trajectories.
Independent raw protocol, finite timing/boundary, exact64-dispatch/46,592-tile/
381,681,664-upload-byte/23,068,672-download-byte checks pass for each FPGA
trajectory. All10 measured CPU/FPGA pairs match tokens, and saved-logit/source
audit passes. Maximum logit error0.00912571.

| Backend | Request P50 s | TTFT P50 s | Generated tokens/s |
|---|---:|---:|---:|
| CPU | 4.371389 | 3.395606 | 0.893049 |
| FPGA attention + host model | 38.042542 | 26.519945 | 0.107939 |

[Raw evidence and audit](evidence/llama-benchmark128-full01/audit.json).
The prefix run also completed and independently passed source/logit/raw-sample/
traffic review.

| Mode | Backend | Request P50 s | TTFT P50 s | Generated tokens/s |
|---|---|---:|---:|---:|
| Prefix | CPU | 4.384288 | 3.369598 | 0.900764 |
| Prefix | FPGA attention + host model | 24.061210 | 14.732242 | 0.162411 |

Request median ratio full/prefix1.581074, TTFT ratio1.800130, throughput
ratio1.504659. CPU request median ratio0.997058; CPU drift is small in this
comparison. Both modes'20 measured CPU/FPGA pairs match all output tokens;
corresponding saved full/prefix native/teacher/free logits are bitwise equal.
Prefix exact traffic:32,256 tiles,264,241,152 upload bytes,23,068,672 download
bytes per trajectory. [Paired evidence](evidence/llama-benchmark128-pair01/comparison.json).

The longer input shows a substantial measured schedule benefit in this tested
session, while32-token request changes remain inconclusive. Retain prefix
opt-in for further numerical validation. FPGA remains slower than native CPU;
no full-model acceleration claim follows. [Both-pair summary](evidence/llama-benchmark-complete01/summary.csv).

Commands: [Llama reproduction](llama-instruct-reproduction.md).
Numerical scope and fixed-date chat: [Llama acceptance](llama-instruct-acceptance.md).

## Measured control-path costs (full-grid128→4)

The following are **means of the same ten requests**, so additive residuals
are valid; sums of independent medians would not give this decomposition.

| Host timing region | Mean seconds | Share of request |
|---|---:|---:|
| Head preparation | 1.3625 | 3.68% |
| DMA upload calls | 4.1079 | 11.09% |
| Descriptor submit | 13.0162 | 35.12% |
| Completion wait/poll | 8.8053 | 23.76% |
| Output download calls | 0.5867 | 1.58% |
| Other time inside single-head region | 2.5257 | 6.82% |
| Outside single-head regions | 6.6536 | 17.95% |
| Request | 37.0580 | 100% |

The last two rows before total are residuals, not newly instrumented stages.
Outside-head time includes model operations, conversion, grouped validation,
stacking and framework work; it cannot all be assigned to MLP or Python packing.
Completion wait includes hardware progress plus polling/MMIO/scheduling; it
is not an FPGA execution counter. No cycles/bubble claim follows.

`mmio.py::DescriptorPort.submit`, frozen `e8ff17ed`, writes26 descriptor words
and reads each back because `XDMATransport.observable_write_response=False`.
Together with idle/START/submitted-job/post-START-state checks, each healthy
submit makes27 writes and29 reads =56 MMIO API operations. At46,592 tiles, that
is2,609,152 submit operations/request, excluding completion/ACK operations,
initial capability checks and polling retries. Average submit279.37us/tile;
wait188.99us/tile. These are software API operation counts, not syscall or
PCIe TLP counts. Two upload calls/tile additionally produce93,184 DMA writes;
5632 output blocks produce5632 download calls.

This supports prioritizing control granularity and submission overhead after
the baseline matrix completes. Preserve shadow/readback/start validation in
any same-bitstream optimization; do not remove checks or cache shadow state
across unobserved reset epochs. A native ordered batch helper could reduce
Python crossings while retaining the exact checked protocol; it still performs
PCIe readbacks and needs fault/interrupt validation. A hardware descriptor
queue/fetcher is a separate RTL/image stage and must be validated independently.
Neither optimization is implemented or assigned a projected speedup here.
[Derived data](evidence/llama-control-cost01/analysis.json).
