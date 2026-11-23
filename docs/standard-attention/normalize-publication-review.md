# Normalization publication timing diagnosis

Read-only post-place diagnostic of the QK-staged, pre-PV-FTZ implementation
`/tmp/fsa-nm37-standard-implementation.aQe8OO/design/obj/post_place.dcp`:
report run `/tmp/fsa-qk-postplace-diagnosis01` exits 0; checkpoint SHA256 remains
unchanged. Original 150MHz/APB100 constraints were restored from the checkpoint,
not added or relaxed. This is **post-placement estimated routing**, not final
route acceptance or timing of the newer FTZ package.

Global setup WNS -1.346 ns / TNS -18783.422 ns / 54381 failing endpoints;
hold WHS -1.923 ns / 7628 failing endpoints; pulse-width worst slack 0.000 ns
with no failing pulse endpoints. These do not pass timing.

Worst setup starts at normalization lane 4 FMA
`norm/arithmetic/m_4/rawFMA/alignShiftAmt2_reg[7]/C` and ends at
`norm/out_bits_reg[352]/CE`. Data delay 7.742 ns = logic 1.737 ns + estimated
route 6.005 ns (77.564%); 23 levels (4 CARRY8, 19 LUTs). Netlist detail shows
FMA rounding/output feeding the combined result-validity logic, then publication
control. This is not a global reset-distribution path. The current normalization
PRODUCT phase checks all lanes and publishes output in the same edge, coupling
arithmetic, cross-lane error reduction and output enables.

Candidate repair: capture each lane's product and local error bit first, then
in a separate publication cycle reduce the held flags and expose held data.
Preserve arithmetic order, precision, underflow rejection for normalization,
valid/ready ownership, reset discard and PE stages. This adds one normalization
publication cycle per feature, not a relaxed timing constraint. Unit reset and
backpressure tests, whole-core/model regressions, isolated physical and fresh
full-board timing must evaluate it before claiming benefit.

Evidence: `evidence/qk-postplace-diagnosis` contains the report command,
checkpoint hash and compressed clocks/timing/top30 paths. Existing full-route
jobs remain unchanged and their eventual results must still be reviewed.
