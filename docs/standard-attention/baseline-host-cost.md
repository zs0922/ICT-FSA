# Host cost and traffic scaling from completed Qwen baselines

These measurements use the frozen `e1516238` backend and the unchanged experimental
SA01 image on151. They precede the prepared-GQA candidate. Each row uses10 measured
FPGA requests, excluding cold and warmup. Source data are the three expanded Qwen
baseline evidence groups linked from [expanded-baseline.md](expanded-baseline.md).

| Input / generated tokens |5 /16|32 /8|128 /8|
|---|---:|---:|---:|
| Whole request P50 seconds |13.6918|14.2077|68.6204|
| Head preparation P50 seconds |4.7048|5.1097|26.6770|
| Upload P50 seconds |0.6527|0.9218|5.1547|
| Control submit P50 seconds |1.8952|2.3998|14.6744|
| Wait/poll P50 seconds |1.6203|2.0353|10.6253|
| Readback/unpack P50 seconds |0.4993|0.2999|0.7100|
| Head total P50 seconds |10.0124|11.4143|61.1375|
| Completed tile jobs/request |8960|11200|56896|
| Uploaded bytes/request |146800640|183500800|932184064|
| Downloaded bytes/request |58720256|33030144|55050240|

Stage medians do not sum exactly to median total. Grouped validation/conversion,
model CPU operations and other overhead also lie outside these head sums.
Wait includes Python polling/scheduling and is not pure arithmetic time.

## Independent task/traffic calculation

For batch1, L prompt tokens, N generated tokens,28 layers,16 Q heads, and d128,
the current serial scheduler has

```
head_jobs = 28 * 16
tiles = head_jobs * (ceil(L/16)^2 + sum(ceil((L+i)/16) for i in 1..N-1))
output_tiles = head_jobs * (ceil(L/16) + N - 1)
upload_bytes = tiles * (8192 QK bytes + 8192 V bytes)
download_bytes = output_tiles * 8192
```

It submits the full query/key block grid for prefill; causal masking happens
inside the accelerator. Padded blocks use the full physical tile payload.
These formulas reproduce all three observed tile/byte counts exactly. GQA shares
semantic K/V heads, but the baseline still uploads each query head's tile payload.
At128 input tokens,932184064 upload bytes are889MiB per request; this is actual
submitted byte volume, not the model's KV-cache storage footprint.

## What preparation optimization can and cannot solve

For each individual measured request, holding every other measured cost fixed,
compute `T/(T - prepare)`; then take the median across10 requests. This hypothetical
complete elimination of preparation gives1.545×,1.563× and1.643× respectively.
Eliminating both preparation and control-submit costs would give1.978×,2.127× and
2.544×. These are stage-removal counterfactuals, **not forecasts or validated gains**;
real changes can also alter scheduling, polling and overlap. Raw per-case median
calculations are in [evidence/baseline-host-cost01/per-request-bounds.json](evidence/baseline-host-cost01/per-request-bounds.json).

Thus the queued packing/GQA preparation change is worth measuring but cannot by
itself establish CPU competitiveness on these workloads. It leaves tile count,
upload volume and board computation unchanged. Acceptance must first compare
identical traces and final outputs, then measure total request improvement.

Follow-on experiments should isolate descriptor submission, repeated transfer,
and wait components. Resident/shared KV or descriptor batching needs explicit
ownership and error-recovery semantics; do not bypass validation to gain speed.
Host-side pruning of fully masked future blocks could reduce causal prefill jobs,
but would require a separately verified effective-KV-length/last-tile schedule;
it is not enabled or credited here. Hardware counters are still needed before
calling the10.6-second polling interval an arithmetic bottleneck or bubble rate.
