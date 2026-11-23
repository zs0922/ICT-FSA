# Preserved PV-internal / softmax-external routed failure

The frozen `uddmtd` build terminates with exit 1 at the global setup gate.
Its input hashes have been independently rechecked after termination. This
build uses `fsa-package-softmax-pv-internal-01`, predating internal softmax,
normalization/finalize/QK staging, FTZ repair and score-prefetch. It is not the
current source candidate. The original post_route DCP and all reports remain.

| Metric | Routed result |
|---|---:|
| WNS | -8.969 ns |
| TNS | -736853.375 ns |
| Setup failing endpoints | 169575 / 539310 |
| WHS / hold failing endpoints | 0.000 ns / 0 |
| Pulse worst slack / failures | 0.000 ns / 0 |
| Total CLB LUTs (SLR sum) | 424028 |
| CLB registers (SLR sum) | 235894 |
| DSP | 514 |
| Block RAM tiles | 60 |

Worst path: `scores/online/index_reg[2]_rep__2/C` to
`scores/online/delta_reg[1][11]/D`, both at the 6.667 ns DUT period.
Data delay 15.642 ns = logic 3.916 ns + route 11.726 ns (74.965% route).
There are 43 logic levels, including 16 CARRY8 and one RAMS32. This corroborates
the indexed operand / FP arithmetic path targeted by later softmax internal
staging; no additional RTL change is justified solely from this old run.

Evidence: `evidence/pv-internal-routed-failure`. Hold/pulse pass does not offset
setup failure. Route/DRC/CDC acceptance is not claimed. No bitstream exported.
