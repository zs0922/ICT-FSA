# Single-outstanding AXI write response guard

`attention_write_id_guard.sv` adds a two-bit local AWID/BID boundary to the
existing ID-less, single-outstanding writer. It is an isolated prototype, not
board interconnect integration. AWID is always zero; an interconnect must remap
and restore that local ID without collision with other masters.

AW and W are transparent and independent. W may precede AW, including partial
W traffic followed by gaps. The guard records any W handshake for `busy`, AW
acceptance, and WLAST acceptance. It accepts a response only when both AW and
WLAST have handshaken and BID equals zero. Handshakes on the current edge count,
so the final W and/or AW may coincide with the B response. Legal B data/RESP and
backpressure pass unchanged. A legitimate B handshake releases the transaction.

An unknown BID, unsolicited B, or B before AW/WLAST is consumed and isolated:
`u_b_valid` stays low, `fault_now` rises combinationally for that handshake, and
`protocol_error` latches on the edge. A bad response does not release real
ownership. A later legitimate response may drain the original transaction even
after a fault. The integrator must suppress success publication and new task
admission with both `fault_now` and sticky `protocol_error`.

Fault does not retract an offered AW or W. The caller blocks new jobs and
successful completion, while maintaining offered valids and payloads until
acceptance. An already-started bounded tile may finish further bursts if its
legitimate responses arrive. Its entire output remains invalid; this is not
abort-at-current-burst behavior. The guard does not cancel writes or undo effects.
If the fabric supplies only the wrong BID and never the correct response,
quiescence cannot be inferred; recovery requires coordinated fabric/device reset.

This guard is not a general AXI protocol checker: burst lengths, W beat counts,
WLAST placement, address legality, and strobes remain the upstream writer's
contract. It assumes at most one write transaction until a legitimate B returns.
Duplicate AW/WLAST acceptance latches an additional protocol error, but callers
must not use that diagnostic as admission control. No new-burst throttle or
write rollback is provided. Reset is permitted only at actual fabric quiescence
or as a coordinated fabric reset; `busy` is ownership/activity, not sticky error.

Run the isolated handshake and fault tests:

```bash
bash prototypes/standard_attention/run_attention_write_id_guard.sh
```

The runner records source hashes and tool versions. This test validates transport
and completion ownership only; it does not validate arithmetic or board timing.
