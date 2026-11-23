# Generated HBM startup controller and combined attention path

The combined simulation now instantiates the actual generated `HBMStartupControl`. Its `trafficReady` drives the actual generated HBMAXIStartupGate; this replaces the earlier fixture shortcut that enabled the gate from core initialization. Control Buffer, AXI4StandardAttention, the real arithmetic core, xbar and metadata adapter remain connected with concurrent synthetic XDMA-side reads and writes.

The fixture drives APB_COMPLETE explicitly: there is no HBM PHY or vendor APB initialization model. AXI has a four-tick period and APB a six-tick period, representing the 150:100 ratio. APB phase advances continuously across resets. The existing attention workload keeps its 96-edge core flush check, then deliberately delays APB completion another 17 AXI cycles and verifies that no memory request passes the gate. Completion is then asserted and traffic must open within a bounded interval with both reset-release outputs asserted.

Cold reset is coordinated across core, interconnect, source fixtures and behavioral memory. This test does not claim a lossless AXI-only warm reset. No reset/clock constraints or production RTL are changed.

## Independent startup scenarios

`run_generated_hbm_startup.sh` tests the same emitted startup controller and inline synchronizer without the expensive arithmetic core. Nine AXI/APB half-period combinations and three phases exercise 27 scenarios:

- APB stopped while AXI runs: AXI reset must remain asserted and traffic blocked.
- APB reset release requires three local edges; AXI reset release follows APB release and three eligible AXI edges.
- No traffic readiness before completion; readiness after a valid completion level propagates.
- Completion loss after startup blocks traffic and remains blocked even if completion returns.
- Common reset assertion clears readiness and resets without either clock running.
- Restarting clocks and repeating cold initialization restores readiness.

These are digital protocol checks, not metastability or physical CDC acceptance. The full board PLL qualification/PCIe reset controller and vendor interfaces remain outside this fixture. Broader reset-under-live-memory faults and unexpected response IDs still need their own bounded recovery analysis.

## Reproduction

```bash
bash prototypes/standard_attention/run_generated_hbm_startup.sh "$ELAB_RESULT"
bash prototypes/standard_attention/run_nm37_startup_path.sh "$ELAB_RESULT"
# Use the second runner's result directory:
"$FSA_CONST_PYTHON" examples/standard_attention/verify_mmio_attention.py "$STARTUP_RESULT"
"$FSA_CONST_PYTHON" examples/standard_attention/verify_attention_readback.py "$STARTUP_RESULT"
```

Source hashes are checked before/after each run. Outputs are never reused. Numerical thresholds remain unchanged. Simulation fixture cycles are not hardware performance, and no bitstream, board or real-model result is claimed.

## Accepted checkpoint

Frozen-source runs `/tmp/fsa-generated-hbm-startup.irciiz` and `/tmp/fsa-nm37-startup-path.gNoH6p` completed successfully. Evidence is archived in `evidence/nm37-startup-path-checkpoint/` with SHA256 manifest.

- Standalone: 27 clock/phase scenarios, 36,315 checks.
- Combined: 29 tiles, 17 completed jobs, five rejected descriptors, 119 pre-completion blocking checks.
- Concurrent synthetic XDMA traffic: 31,919 reads and 20,325 writes; simultaneous AR/AW demand observed for 500/540 cycles.
- Attention memory traffic: 506 AR, 7,136 R beats, 134 AW, 1,856 W beats, 134 B; zero W-before-AW.
- Across C++ workload, worst true-exp mixed error 2.57985208e-5. Independently captured 256-value tile: FP64-reference max absolute/mixed error 2.4721220255208287e-5 (unchanged limit 0.002); arithmetic-oracle readback error zero. This independent capture does not cover every tile.
- 86,373 fixture cycles are a simulation diagnostic, not a board latency measurement.

No production RTL, PE depth or bitstream changed. Physical CDC/timing, vendor interfaces, full model schedules and unexpected-ID recovery remain pending.
