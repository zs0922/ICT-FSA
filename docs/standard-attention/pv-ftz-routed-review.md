# PV-FTZ predecessor: final routed failure and driver isolation

Frozen implementation `G3vGhc` is terminal. Vivado explicitly fails its global
max-timing gate; the Bash wrapper separately exits 127 after interpreting
`-ip-vivado-tcls` as a command. All frozen RTL/Tcl/IP input hashes independently
verify unchanged. This candidate precedes normalization publication and the
score/PV output loading stages; its result cannot certify those newer packages.

| Final metric | Result |
|---|---:|
| WNS / TNS | -2.425 / -142769.422 ns |
| Setup failures | 150393 / 596943 |
| WHS / hold failures | +0.003 ns / 0 |
| Pulse worst / failures | 0.000 ns / 0 |
| Fully routed / routable nets | 687560 / 687560 |
| Routing errors | 0 |
| LUT / FF | 414131 / 277595 |
| DSP / RAMB36 | 514 / 60 |

Worst path: normalization `protocol_error_reg/C` to PV
`committed_history[90].history_reg[90][52]/CE`. Data delay8.524 ns consists of
1.068 ns logic and7.456 ns route (87.471%), ten LUT levels. Current RTL still
connects global error gating to numerator readiness, then the final PV output
handshake enables parallel history publication. This is a specific possible
next control-fanout target, not evidence that an untested extra stage is safe.
Wait for current candidate timing and preserve atomic history/error behavior
when evaluating any change.

DRC summary contains1748 findings:823/385/514 DSP pipelining warnings, one
BUFG cascade, one no-routable-load,24 advisories; no Error/Critical summary
entries. Warnings remain visible, not globally waived. Complete CDC, clocks,
exceptions, timing and resource reports: `evidence/pv-ftz-routed-failure`.
No bitstream exported; routing completion does not compensate for setup failure.

## Prevent live-driver edits from corrupting completion status

The long-running Bash driver was edited to add reset annotation after this job
started. Bash can resume reading the changed file after Vivado returns. The
observed command fragment and exit127 are consistent with that offset shift;
Vivado's own explicit setup failure remains the authoritative timing outcome.
The saved127 is retained, not rewritten as1 or success.

For **future** launches use:

```bash
python3 prototypes/standard_attention/run_frozen_implementation.py "$ELAB"
```

The entry captures the complete Bash body before launch, runs `bash -c` with
original `$0`/arguments, and saves body/hash/exit status in a new temporary
launch directory. Existing long-running drivers are not edited or restarted.
The implementation itself still freezes RTL/Tcl/IP inputs as before. A live
mutation regression verifies that replacing the source driver during a wait
cannot change the executed body, arguments or failure exit code. This protects
the launch script; it does not authorize edits to other inputs during capture.
