# Score finalization pipeline

The constrained synthesis diagnostic identifies a -3.015ns setup path at
6.667ns: scale register through FP32 multiplication and maximum comparison to
maxima enable (9.396ns, 41 logic levels). This change registers accepted score
operands, uses two internal FMA stages, captures scaled scores, then validates
and updates the tile maximum in a separate commit cycle. The sequence requires
five clocks per accepted key beat instead of one; upstream backpressure is
explicit. Head scale, absolute causal/padding masks, numeric-domain screening
and all sixteen-beat tile publication semantics are preserved.

The captured key index stays fixed until commit, so its keep mask remains
aligned. Invalid incoming values/indices fail immediately; invalid computed
values fail at commit. No tile is published until the last beat commits. Reset
returns to idle and abandons intermediate arithmetic; intermediate payload is
overwritten before the next publication. The integrated ScoreScaleFMA clock is
now connected explicitly; its unused reset remains pruned.

Standalone test `/tmp/fsa-score-finalize.nKpPrq` passes 172 tiles, 44032 output
words, 65216 maximum checks, 15 rejected transactions and 80 new reset/restart
boundaries covering operand/FMA/result/commit ages across all sixteen beats.
Independent host FP32 fma, exact masks/maxima, signed-zero and finite exponent
boundary checks remain unchanged. Direct feed fixtures now honor in_ready
instead of assuming a one-cycle input cadence. Final exit is zero with source
hash verification. Evidence: `evidence/score-finalize-staged`.

The integrated candidate also enables two-stage reciprocal and final
normalization products. All integrated compile entries that instantiate
ControllerAttentionParts now set `FSA_NORMALIZE_PRODUCT_PIPELINE`, matching the
explicit `NormalizeArithmetic` stage parameters; standalone optional/default
configuration is unchanged. Package generation is running at
`/tmp/fsa-package-all-arithmetic-staged-01`. Whole-core, real captured inputs,
board elaboration and full timing validation remain required. The normalization
2/2 isolated route is still pending, so no 150MHz closure claim is made.
