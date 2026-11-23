# Register PV output before normalization validation

Read-only post-place diagnosis of normalization-publication candidate NBJ5Ux
exits 0 and leaves its checkpoint hash unchanged. WNS=-0.850 ns,
TNS=-7680.716 ns (28665 setup failures); WHS=-0.903 ns (6815 hold failures).
This is a placed checkpoint, not final routed acceptance. Evidence:
`evidence/normalize-postplace-diagnosis`.

Worst path: PV emit_index[3] replicated register -> normalization lane 6
rawFMA DSP CEB2. Data delay 7.403 ns = logic 0.715 + route 6.688 ns
(90.342% route), nine levels including MUXF7/MUXF8. PV originally reads
`shadow[emit_index]` combinationally into normalization validation/control.

Candidate adds PREFETCH to PV: capture one 512-bit shadow entry, then EMIT
holds the payload and index under backpressure. After a non-final handshake,
increment index and return to PREFETCH. History still commits only on the
final output handshake. Payload has no reset; state prevents stale publication.
Adds one loading cycle per feature (16/64/128 per tile), without changing PE
or arithmetic stages, operation order, FTZ or input rejection. It is a timing
experiment, not a measured speedup.

Three tests reset/restart immediately after output beats 0, 7, 14, while the
next output loads; existing recurrence, fresh/history, stalled-output and
arithmetic reset tests remain. Unit run `/tmp/fsa-pv-accumulate.99mxUr` and
new package `/tmp/fsa-package-pv-prefetch-01` are pending. Older live packages
remain frozen. Integrated, long-context, real-input and physical acceptance
are required for this exact candidate before it can replace prior results.

## Unit acceptance

The unit process exits 0 and verifies its source hashes: 190 tiles, 65792
output words, 6170 stalled checks, 25 rejected cases, 121 resets, 385086 cycles.
All 85 arithmetic phase abort/restarts and three new output-prefetch restart
cases pass. Evidence: `evidence/pv-prefetch-unit`. Package/integrated/physical
acceptance remains pending.
