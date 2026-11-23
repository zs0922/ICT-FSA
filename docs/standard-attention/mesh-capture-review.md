# Real mesh → FP32 capture: independent integration review

This review describes acceptance requirements and source-derived risks for the
standalone d64/d128 dot-product integration. It does not report a new test run.
Reviewed sources: `GenerateMeshProbe.scala`, `test_mesh_probe.cpp`,
`score_capture.sv`, `score_tile.sv`, `real_score_capture.sv`, and the existing array
integration/mesh review documents. All prototype paths are under
`prototypes/standard_attention/`.

## Arithmetic contract

The 16×16 mesh stores FP16 Q/K operands and emits FP32 partial scores before CMP.
For lane/query c, key beat j, slice s, the bit-level reference must use the actual
bottom-to-top PE order, not a library's arbitrary dot-product reduction:

```
partial = FP32(+0)
for r = 15, 14, ..., 0:
    partial = EasyFloatFMA(Q16[c, 16*s+r], K16[j, 16*s+r], partial,
                           target=FP32, rounding=RNE)
if s == 0:
    score[c,j] = partial
else:
    score[c,j] = EasyFloatFMA(score[c,j], FP32(1), partial,
                            target=FP32, rounding=RNE)
```

Use four slices for d64 and eight for d128, in ascending slice order. Slice 0
**assigns** the partial value; it does not add to stale storage. This architecture
rounds after each PE FMA and after each inter-slice addition. It need not match a
single sequential d64/d128 FMA chain, a real-number dot, or Torch's reduction
bit-for-bit. A different reduction tree is not interchangeable merely because
both accumulate in FP32. No scaling, masking, max, exp, denominator or PV is part
of this score-only contract.

For bounded, finite normal values, a binary32 `std::fma` scoreboard can independently
check the intended schedule when compiler options prohibit reassociation/fast-math.
Inputs must already be representable FP16 values, and every intermediate must stay
within the chosen normal/zero domain. Arbitrary host IEEE values are not a complete
EasyFloat oracle: `FloatPoint.to_raw()` flushes subnormal inputs. NaN/Inf, FTZ,
underflow, overflow and signed-zero corner cases require the staged PyEasyFloat
reference and dedicated acceptance before claiming support.

Required discriminating fixtures include an asymmetric tile, a single feature
impulse, different contributions in each slice, and low FP32 bits retained across
slice cancellation. For example, one slice produces `(1+2^-10)^2 = 0x3f804008`,
then another produces -1; intervening FP16 conversion is detectable. Use a
rounding-sensitive order fixture as well: pure powers-of-two slice fingerprints
catch missing/duplicate slices but cannot prove ordered accumulation.

## Source-derived protocol risks

| Boundary | Current behavior | Required integration rule |
|---|---|---|
| Begin | Accepted only in IDLE, with all banks ready and slices in {1,4,8} | Hold descriptor until handshake; latch it for the tile. Unsupported descriptors must not be mistaken for a running task. |
| Reservation | CAPTURE starts on the edge accepting reserve | The first capture must be **after** that edge; a capture on the reserve-handshake edge is currently outside CAPTURE and raises protocol_error. |
| Mesh output | Fixed-latency valid stream; no backpressure | Reserve the complete 16-beat wavefront before issuing its dot wave. Never route downstream ready into PE timing. |
| Alignment | Raw lane c delayed 15-c cycles | Delay data and valid together. All 16 aligned valid bits must agree; a partial valid vector must fail explicitly, not be silently reduced with AND/OR. |
| Capture storage | One 16×512-bit buffer, then DRAIN | No next wavefront until the next reservation. Last beat moves to DRAIN; an extra beat must diagnose protocol_error. Gaps are accepted by capture but unexpected gaps in a fixed mesh wave must still be detected by the test. |
| Bank input | All 16 banks consume a beat together | Unequal per-lane adder stalls must not shift query/key identity. Banks must keep matching output indices. |
| Slice overlap | Next reservation can follow last bank input before its add response retires | Safe only because the new wave goes into the capture buffer and bank feed waits for all banks. Exercise this overlap; reserve_ready alone does not mean arithmetic completed. |
| Completion | Top FSM can enter OUTPUTS while final bank add is pending | Tile completion is final output handshake, not last capture/feed or reserve readiness. out_valid waits for every bank. |
| Output | All banks advance on the same out_valid && out_ready | Payload and index remain stable during stalls; consume exactly indices 0..15 once. |
| Error | protocol_error is sticky until reset; state machine does not abort automatically | Treat it as task failure and abort/reset, not as an informational warning while consuming scores. |

The real-adder test wrapper can withhold `sum_valid` via `response_enable`; this is
a test stall injector, not a generic AXI-style promise that valid stays asserted
until ready. The bank is always ready while awaiting a response, and the wrapper's
held result must remain intact until the actual handshake. Production integration
must state its own interface contract explicitly.

## Reset and invalid-token handling

Mesh links use intentionally unreset pipeline registers. Resetting the capture and
adder alone does not delete a dot wave already in flight. Reset/abort must clear
all new valid state and either flush upstream valid tokens by design or hold the
receiver/issuer inactive for a proven drain interval. The existing direct-drive
mesh test uses 6×N invalid cycles after reset; that is evidence for its harness,
not an automatically sufficient interval for future controller/scratchpad queues.

Test aborts during Q loading, K flight, partial capture, pending adder response and
stalled final output. After the documented reset/drain sequence, launch a different
tile and verify no stale word or response is attributed to it. Poison payloads
with valid=0 must not change data, arithmetic counts or output counts. Also test
A/B/A tile reuse without reset; bank memory need not be reset because the first
slice must overwrite all 256 entries before any later slice reads them.

## Acceptance record for the connected harness

Require the following as separate observable checks, not only final numeric output:

- Real current-source PE/FMA mesh and real FP32 FMA adders; provenance rejects stale
  arithmetic classes from bootstrap JARs. C++ supplies operands/controls and an
  expected scoreboard, never synthetic arithmetic responses.
- d16, d64 and d128 completed tiles, each with exactly `256 * slices` captured words,
  `256 * (slices-1)` accepted additions, and 256 output words. Count aborted work
  separately. Check `(tile, slice, query lane, key beat)` identity at boundaries.
- No output before all slices; no extra aligned valid beats outside expected windows;
  all lane valids equal and all bank output indices equal.
- Independent lane request/response stalls, delayed reservation, entire-wave capture
  with arithmetic blocked, and output stalls including first/last beats. Verify
  stable data/index under output backpressure.
- Final response delayed in one lane, plus next-slice capture before prior arithmetic
  retires where supported; no premature completion or buffer overwrite.
- Reset/abort/reuse cases above, explicit malformed extra/unreserved capture tests
  if the wrapper exposes a controllable injection point, and bounded timeout for
  every expected handshake. List any uncovered case instead of claiming coverage.
- Record seed, source hashes, tool versions, result directory, process exit code,
  exact word/addition counts, and mismatch cycle/lane/bits on failure.

A passing connected harness establishes sliced QK dot extraction and accumulation
for its tested schedule/domain. It still excludes production ISA/compiler,
scratchpad/InputDelayer timing, online masked softmax, PV/normalization, model
inference, FPGA implementation frequency/resources and board throughput. None of
those later gates can be inferred from an isolated Verilator pass.

## Next production integration boundary

`ExecutionPlan.computeDone(timer)` and the retirement logic in
`MatrixEngineController` currently describe fixed schedule time, whereas the new
capture/addition path has a backpressured completion boundary. Do not reuse the
old timer as successful score-tile retirement: wait until all expected captures
and FP32 responses have retired (and define whether retirement additionally
requires downstream final-score consumption). Keep SRAM read-consumed/semaphore
release distinct from final-score completion. Propagate reservation credit before
dot issue, completion and sticky error/abort into the controller.

The direct mesh harness bypasses the `FSA.scala` scratchpad/InputDelayer path.
Its measured Kbase-relative latency does not prove plan-relative launch/retirement
through those stages. A controller-level integration test must check actual memory
read requests, returned operands, command effects, score tokens and completion,
including stalls and resets, before replacing the existing fused attention plan.
