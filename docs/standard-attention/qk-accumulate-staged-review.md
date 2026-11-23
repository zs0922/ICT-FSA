# QK partial-score accumulation pipeline

The all-arithmetic candidate still has synthesis WNS -2.496ns, with a 44-level
indexed partial-score memory -> FP32 FMA(a,1,b) -> held-result path. See
`evidence/all-arithmetic-synthesis`; no routed timing pass is implied.

The candidate captures both operands on the request handshake, enables the
existing two internal FMA stages in `ControllerScoreParts`, waits for their
result, and holds the response until accepted. Each lane retains one outstanding
operation. At request edge t0 operands latch; internal stages sample at t1/t2;
the wrapper captures the settled result at t3 and exposes valid after that edge.
No subsequent request can overwrite pending operands or a held response. Reset
clears pending/full ownership; arithmetic payload registers need not reset to
zero because new valid ownership requires fresh operands and the full wait.

Only the standard-attention score wrapper changes. PE arithmetic/pipeline,
legacy production defaults and the ordered accumulation recurrence are unchanged.
The extra cycles are a frequency tradeoff, not a throughput improvement claim.

Actual controller + BankedSRAM + InputDelayer + 16x16 mesh regression passes
in `/tmp/fsa-controller-score.kJyOBn`: d16/d64/d128 A/B/A, 1792 final scores,
5888 adds, 15360 SRAM-data and 15360 PE-wavefront checks, 400 blocked-response
cycles, seven no-credit rejections, and 6506 fixture cycles. Five additional
request/stage/result boundary reset-and-restart sequences pass, ending at 13511
cycles. Ordered cancellation and precision fixtures are compared bitwise with
the existing reference; tolerance was not changed. Source hashes recheck cleanly.
Evidence: `evidence/qk-accumulate-staged`.

A new package is being generated at `/tmp/fsa-package-qk-accumulate-staged-01`.
Whole-core, generated startup, model-capture replay and new physical results are
still required. Existing running jobs retain their earlier frozen packages and
cannot certify this revision.

```bash
bash prototypes/standard_attention/run_controller_score.sh
bash prototypes/standard_attention/package_attention.sh /tmp/new-qk-staged-package
bash prototypes/standard_attention/run_packaged_attention.sh /tmp/new-qk-staged-package
```
