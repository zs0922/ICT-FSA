# QK-staged predecessor: final routed failure

Frozen aQe8OO is terminal. The recorded process exit is 127; its Tcl log
explicitly fails the global max-timing gate after producing the routed DCP
and all audit reports. Do not reinterpret 127 as success or missing reports.
The wrapper and an independent post-run check verify frozen input hashes.
No image was exported. This precedes PV FTZ, normalization publication and
score/PV output-register candidates.

| Metric | Final routed result |
|---|---:|
| WNS / TNS | -1.781 / -69043.438 ns |
| Setup failures | 108651 / 595913 |
| WHS / hold failures | +0.005 ns / 0 |
| Pulse worst / failures | 0.000 ns / 0 |
| Fully routed / routable nets | 687381 / 687381 |
| Routing errors | 0 |
| LUT / FF | 414037 / 276726 |
| DSP / RAMB36 | 514 / 60 |

Worst path is normalization lane1 rawFMA alignShiftAmt2_reg[8]/C to
normalization out_bits_reg[165]/CE: delay8.172 ns, logic2.315 ns, route5.857 ns
(71.672%), 23 levels including four CARRY8. This confirms the motivation for
the later normalization publication cut. It does not establish timing of
those later sources; no extra RTL change follows from this old path alone.

DRC has 1743 findings, none Error/Critical in its summary: DSP pipelining
818/385/514 warnings, one BUFG cascade warning, one no-routable-load warning,
24 advisories. These are retained for review, not blanket waived. CDC,
exceptions and check_timing are archived too.
Evidence: `evidence/qk-staged-routed-failure`. Hold/pulse/route completion
do not compensate for setup failure.
