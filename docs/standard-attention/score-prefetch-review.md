# Score output register candidate

## Observed board path

Read-only diagnosis of PV-FTZ predecessor `G3vGhc` post-place checkpoint exits 0
with checkpoint SHA256 unchanged. Setup WNS -1.204 ns / TNS -22535.578 ns,
66835 failures; hold -2.328 ns / 7660 failures; pulse slack 0 / no failures.
These are placement estimates, not final routed timing. Evidence:
`evidence/ftz-postplace-diagnosis`.

Worst path: `.../scores/scores/finalize/emit_index_reg[0]_rep/C` to
`.../scores/online/index_reg[3]_rep__6/D`, 7.574 ns (logic 0.579, route
6.995 ns = 92.355%), eight logic levels (LUT4=1, LUT5=1, LUT6=5, RAMD32=1).
Source inspection connects this to `scores[emit_index]`/`keeps[emit_index]`
asynchronous selection followed by online input validation and index update.
The routing-dominated selection/validation path differs from the earlier
normalization arithmetic-to-publication path; placement of independent global
runs changes which one is worst. Final physical benefit remains unproven.

## Candidate and cost

On top of the normalization-publication/PV-FTZ candidate, `score_finalize` adds
a PREFETCH state and registered 512-bit payload plus 16-bit mask. The final
COMMIT is followed by PREFETCH so the last stored beat is visible before read.
PREFETCH reads the selected memory entry unconditionally; EMIT holds payload,
mask and index stable until handshake. After each non-final handshake the
index advances and one new PREFETCH cycle is inserted. Final handshake still
marks tile completion. Payload registers are not reset; state owns validity
and prevents stale output publication after reset.

This adds one loading cycle per emitted beat (16 per tile), independent of
backpressure. It preserves PE depth, arithmetic order, masks, maxima and
interface values. It is a timing experiment, not an accepted speedup or
bitstream. Unit tests add reset/restart while loading after beats 0, 7 and 14;
existing random backpressure/data stability and arithmetic/reset tests remain.
A new package is being built at `/tmp/fsa-package-score-prefetch-01`.
All older model/physical runs use frozen packages and are retained unchanged.
Unit, integrated numerical and physical acceptance of this candidate are pending.

## Unit acceptance

`/tmp/fsa-score-finalize.hkAtms` exits 0 and verifies input hashes: 175 tiles,
44800 scaled words, 64976 maxima checks, 15 rejected transactions, 26982 cycles.
All 80 arithmetic-boundary resets and three new output-loading reset/restarts
pass, along with existing stall stability checks. Evidence: `evidence/score-prefetch-unit`.
Integrated/model/physical acceptance remains pending; no PE stages changed.
