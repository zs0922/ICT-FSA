# Physical-memory and startup guards

These independent modules implement admission protection for the isolated standard-attention core. They do not connect it to NM37 diplomacy, assign a board register page, verify HBM capacity, or make an in-flight local reset safe.

## `attention_board_guard`

The module is purely combinational. Inputs are `head_dim`, `value_dim` (8 bits), `last_tile`, and `qk_address`, `value_address`, `output_address` (64 bits). `descriptor_invalid` is its sole output; sample it for the actual accepted descriptor, not as an unconditional idle error signal.

The physical window is fixed at elaboration by 64-bit `PHYSICAL_BASE` and exclusive `PHYSICAL_LIMIT`. Defaults are 0 and `0x10000000` (256MiB), a deliberately restricted prototype window, **not evidence that a particular board allocation is valid**. A base greater than or equal to the limit rejects all descriptors. Nonzero bases are supported.

Checks are independent of software-provided allocation metadata:

- Head and value dimensions must each be 16, 64 or 128.
- QK occupies `64 * head_dim` bytes; V occupies `64 * value_dim` bytes.
- Final output occupies `64 * value_dim` bytes. When `last_tile=0`, output address and span are unused and ignored, including alignment.
- Every used base address is 32-byte aligned and no lower than the fixed physical base.
- Every exclusive end is formed and compared at 65 bits and must be no higher than the fixed limit. Carry beyond 64 bits is rejected. A descriptor ending exactly at the limit is allowed.

This module does **not** replace the existing allocation-aperture, overlap, causal-position or context-continuation checks. The fixed physical guard and existing descriptor guard must both accept, forming the intersection of the physical and allocated regions. It must run before a descriptor creates memory traffic, and before 64-bit addresses are narrowed to the board bus. It is not a combinational VALID mask on live AXI transactions.

Integration should consume an invalid submitted descriptor locally, report a sticky fault, and prevent any QK/V/output request for it. Already committed traffic from other operations still requires proper drain/reset handling. Keep fault priority over same-cycle completion.

## `attention_startup_guard`

Inputs: `clk`, synchronous `reset`. Outputs: `ready`, `flush` (`flush = !ready`). There is no pause, cancellation or soft-reset command.

After a clock edge sampling reset, readiness remains low. Following reset deassertion, the module provides 96 full rising edges with flush asserted; it raises ready immediately after the 96th edge. Readiness then stays high until reset. Asserting reset also masks ready combinationally, but internal initialization state clears on a rising edge; reset must meet the clock-domain reset contract, not be an unsampled glitch.

The board wrapper must keep new control handshakes closed while `ready=0`. Gate both the upstream READY and the downstream VALID of each incoming request channel so a request held through initialization is accepted exactly once. During these 96 cycles the core reset is released and invalid wavefronts drain through its unreset links. Reset plus flush is distinct from draining external AXI: reset still requires a quiescent bus or coordinated fabric reset. Runtime faults must not reuse flush as a way to withdraw accepted requests.

## Independent test

Run from the repository root:

```bash
bash prototypes/standard_attention/run_board_guard.sh
```

The runner creates a fresh evidence directory, hashes its sources before execution, runs warning-clean lint, builds a standalone Verilator model and rechecks source hashes afterward. No generated arithmetic, old bitstream, FPGA or network access is involved.

`board_guard_test_shell.sv` instantiates the default window, a nonzero `[0x1000,0x10000)` window and an invalid empty window. Its independent C++ oracle uses 128-bit arithmetic. Coverage includes each address independently crossing limits, exact exclusive ends, misalignment, high-bit aliases, 64-bit overflow, unsupported dimensions, nonfinal ignored output addresses and randomized descriptors. Startup checks exact 96-edge readiness twice, ready staying open afterward, and readiness masked during reset.

The first diagnostic run passed 6,561 descriptor cases and two startup/reset sequences (326 clock edges), with unchanged source hashes. Root acceptance should independently rerun the frozen sources and archive the new evidence. This isolated result does not establish board timing or full-core integration correctness.
