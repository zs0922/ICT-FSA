# Current acceptance audit: goal remains incomplete

Source checkpoint before this audit: `a0ef9c3e`. Candidate package:
`f91a08048b77b3cb80e990ae33dea1c6dc8cbb936591f8a363c4fb45f30b2e49`.
This audit checks the full objective, not only the passing simulation subset.
The11 evidence groups listed below have74 archived files whose SHA256 values
were independently rechecked. Hash integrity alone is not functional acceptance;
the scope and missing physical evidence are recorded separately.

| Requirement | Evidence inspected | Verdict and missing work |
|---|---|---|
| Standard attention numerical/semantic datapath | Current unit/core/startup/1024-KV recurrence and complete Qwen1792/DeepSeek1344 captured-input RTL replays; independent FP64 tile checks | Pass within documented input/FTZ domain and tested schedules. Captured operands do not feed RTL outputs back into the model; no closed-loop FPGA inference claim |
| Exceptions and reset | Sticky-fault/ownership/timeout coverage map; generated PCIe reset and ResetWrangler tests; current core and121 PV reset scenarios | Digital/component behaviors verified. Real transport failure, outstanding-DMA quiescence, coordinated board recovery and PCIe/HBM retraining remain unverified |
| Whole-board implementation | Current routed setup/hold/pulse, route, DRC,14 bus-skew constraints; actual-source and routed CDC inspection; successful bitgen exit0 | Experimental physical/image gate passes. Production CDC/reset assumptions remain explicit; not a release-approved or board-tested image |
| Model software integration |151 pinned model files, isolated dependency hashes, both actual models loaded; four-token native/teacher/free software trajectories,112 calls per trajectory, saved-logit checks | Qwen and DeepSeek software deployment verified. Zero FPGA calls; concurrent software times are not a fair hardware comparison. Llama weight access remains gated |
| FPGA backend integration | Persistent transport/backend, SA01 checking, eight-case attention runner, model runner and software failure tests | Code and software tests ready; new image has not been confirmed loaded. No board attention output, layer logits or generated tokens obtained from this image |
| Numerical and performance evidence | Captured RTL and deployed software numerical evidence; paired request protocol | Actual FPGA error metrics, same-context model logits, free generation, CPU/FPGA paired TTFT/ITL/request wall time and throughput still absent. Polling time must not become a hardware-cycle claim |
| Reproduction and delivery | Local source pin, clean generator audit, source-to-image guide, image/manifest/qualification checksums on151 and versioned handoff | Experimental reproduction and test entry documented. No claim that unexecuted board commands passed or all production recovery cases are closed |
| Preserve artifacts / local commits | Worktree clean at audit start; new151 runtime/outputs; old directories left intact | No push, no automatic programming, no old-source/build/result replacement |

Rechecked evidence groups: `pv-bank-swap-unit`, `pv-bank-swap-core`,
`pv-bank-swap-startup`, `pv-bank-swap-long-context`, `pv-bank-swap-pcie-reset`,
`pv-bank-swap-reset-wrangler`, `pv-bank-swap-qwen-all`,
`pv-bank-swap-deepseek-all`, `pv-bank-swap-bitstream-export`,
`board-runtime-151-model-env`, `board-runtime-151-trajectories`.
See [exception coverage](exception-reset-coverage.md),
[CDC scope](bank-swap-cdc-review.md) and [151 handoff](board-handoff-151.md).

## External dependency before the next physical step

The same immediate missing prerequisite has now been identified across the
image/full-replay handoff, deployed-software trajectory acceptance, and this
audit: manual loading of the new SA01 image and confirmation of exclusive device
and workspace ownership. Independent software/model preparation has now finished.
No experiment in this audit authenticates the currently loaded board image.
The explicit instruction forbids automatic programming, so the agent must not
invent a confirmation, submit DMA, reset the board or count emulation as FPGA work.

The image on151 is:
`/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238/bits-experimental01/STANDARD-ATTENTION-A150-APB100_EXPERIMENTAL.bit`.
SHA256: `91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43`.
After actual programming and ownership confirmation, recheck device/BDF mapping,
then run the eight-case attention gate, model teacher/free trajectories and only
then paired performance tests. Do not assert that a general request to continue
is evidence of programming or exclusivity. If a board test fails, preserve the
session and diagnose it without automatic reset/retry or software fallback.

The complete objective is therefore **not achieved**. Waiting for manual loading
is an external dependency, not evidence of a defect in the successfully exported
image, and not permission to discard remaining physical acceptance requirements.
