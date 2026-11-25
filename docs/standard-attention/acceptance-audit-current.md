# Current acceptance audit: goal remains incomplete

The Qwen/DeepSeek prepared-GQA comparison, six paired long contexts, eight
diverse-prompt board pairs and four prefix repeated performance pairs are complete.
Llama Instruct also passes both repeated32/128 pairs, both16-output decode/chat
pairs and256/512-input pairs. Its1024-input pair remains active.
EOS-aware `generate()` passes repeated-native software validation; deferred
FPGA full/prefix calls wait for the current matrix to exit and pass rechecks.
No new image was programmed by the agent.

| Requirement | Authoritative evidence | Current verdict and remaining scope |
|---|---|---|
| Standard attention semantics | Current unit/core/startup/1024-KV recurrence, complete Qwen1792/DeepSeek1344 captured-input RTL replays, independent FP64 tile checks; eight actual board cases | Verified within documented numeric/FTZ domain, causal prefill/decode, dimensions16/64/128 and tested tails. Not arbitrary mask or unrestricted numerical-domain support |
| Exceptions and reset | `exception-reset-coverage.md`, current core and121 PV reset scenarios, generated PCIe/ResetWrangler simulations, six prepared-GQA fault injections, and `evidence/posix-interrupt01` real SIGINT tests | Digital/component and host poison behavior verified, including ten real SIGINT cases with emulated transport. This does not verify interruption of actual DMA/MMIO. Physical transport faults, outstanding-DMA quiescence, coordinated recovery and PCIe/HBM retraining unverified. No automatic reset authorized or performed |
| Whole-board implementation | `evidence/pv-bank-swap-bitstream-export`: routed setup/hold/pulse, route, DRC,14 bus-skew checks, bounded CDC review and successful bitgen | Experimental physical gate passes; the same image is operator-loaded and has actual numerical board evidence. Production CDC/reset assumptions remain explicit |
| Actual model integration | `board-results-151.md`, `expanded-baseline.md`; pinned Qwen3-0.6B and DeepSeek-R1-Distill-Qwen-1.5B weights, teacher-forced saved logits and free generation | Actual FPGA outputs feed model computation, with dispatch/completion records and no hidden fallback. User-provided Llama-3.2-1B-Instruct passes6/32/128 input and fixed-date chat full/prefix trajectories; both32/128 repeated Llama performance pairs pass independent review;16-output decode/chat and256/512-input pairs also pass |
| Numerical acceptance | Six completed cases, all60 measured CPU/FPGA pairs token-matching; independently rechecked saved same-context logits and source hashes | Tested short,32 and128-token inputs with8/16 fixed generated tokens; Both models’256→4,512→4 and1024→4 also independently pass (context-extension.md). Limited workload agreement is not broad model-quality acceptance; broader prompts and longer contexts remain |
| Performance baseline | `evidence/expanded-baseline-complete01/summary.csv` and per-case raw compressed samples | Complete frozen baseline with10 measured requests/backend,3 warmups and separate cold requests. FPGA path slower than CPU in all six cases. TTFT,ITL,TPOT,request latency,throughput and stage costs retained; no hardware cycle/bubble measurement |
| Host optimization acceptance | Candidate255c05b1 vectorized layout and invocation-local GQA preparation reuse; `evidence/prepared-gqa-board-attention01` | Eight actual attention cases pass; matched six-case candidate model measurement completed and retained for further experimental use; see prepared-gqa-acceptance.md. All observed request medians improve, with explicit CPU drift and slower-than-CPU limits |
| EOS-aware framework client | [Standard generation](standard-generate-review.md), [strict reference](evidence/generate-native-reference01/review.json) | Actual Llama weights stop at token8 EOT in CPU/software mode,128 attention calls; current FPGA generate worker is waiting, so no FPGA EOS acceptance yet |
| CPU reference integrity | Retained [native discrepancy](evidence/standard-generate-native-difference01/review.json), [matching repeat](evidence/standard-generate-native-repeat02/review.json), strict double-native and pinned-reference gates | One CPU reference outlier remains unexplained; no tolerance relaxed or record replaced. New gate verifies exact current repeats/reference before device open.124 host tests pass; independent result-auditor tests and real software evidence pass separately |
| Reproduction and delivery | `source-reproduction.md`, `pretrained-board-runner.md`, frozen runtime/source/image hashes and retained evidence | Experimental source-to-image/model test entries available. Reproduction documentation links the final candidate decision and separate frozen-host setup; no claim of production recovery acceptance |
| Preservation and publishing | Separate baseline/candidate runtimes and output directories; local commits | Existing source/build/results retained; no push, no automatic programming |

Image SHA256:
`91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43`.
Operator confirmed exclusive `xdma0 → 0000:18:00.0`; mappings/file hashes and SA01
capability were checked. These are not cryptographic readback authentication of
the running design. Physical source pin and host runtime pin are separate, as
specified by the reproduction guide.

The opt-in prefix runtime cb5c4d3f passes eight paired attention cases and four
paired32/128 model trajectories. All four repeated performance pairs
pass independent review; prefix is retained opt-in for further validation. See
[prefix performance acceptance](prefix-performance-acceptance.md). No blanket optimization or repeated long-context performance acceptance is claimed. All six planned long-context pairs now pass independent review:
Qwen and DeepSeek at256/512/1024 input tokens with four outputs. Saved full/prefix
logits are exactly equal, generated tokens match CPU, and schedule-specific tile
and upload counts pass. See [six-pair summary](evidence/prefix-context-complete01/summary.csv).
These one-shot trajectories do not establish repeated long-context performance.
All eight diverse-prompt board pairs now independently pass; see
[prompt acceptance](prompt-board-acceptance.md). This remains limited numerical
coverage, not broad model quality.

## Remaining work in order

1. Complete the actual Llama1024-input full/prefix processes and independently
   audit their saved trajectories, source hashes and exact traffic. Four of five
   finite extension pairs pass; preserve any failure rather than replacing the
   planned workload. See [extension results](llama-extension-results.md).
2. After that matrix exits successfully, the frozen deferred worker rechecks
   every pair, source/reference hashes, same boot and idle device mapping. Its
   two EOS-aware FPGA calls must pass the CPU gate, actual dispatch/traffic/
   saved-logit checks and independent [generation auditor](standard-generate-review.md).
   Queued work is not acceptance.
3. Consolidate final local evidence/README/checksums and preserve all original
   measurements. Native CPU outlier cause remains unverified; the gate prevents
   silent use of a drifting reference. No push or production release is implied.
4. Physical fault/quiescence, coordinated recovery and PCIe/HBM retraining remain
   explicitly unexecuted. No reset/programming is authorized. Closing a process
   is not proof of cancellation. Retain [the boundary](exception-reset-coverage.md);
   software/component tests cannot certify these physical steps.

The full objective remains incomplete while the matrix and FPGA EOS checks run.

## Rechecked foundation records

The archived current-package PV log reports121 resets (including85 arithmetic
phase and3 output-prefetch reset/restart cases). Generated startup log reports
150:100 independently phased clocks,119 blocked-before-ready checks and
concurrent synthetic XDMA traffic. These are digital tests. The export
qualification records package`f91a08048b77b3cb80e990ae33dea1c6dc8cbb936591f8a363c4fb45f30b2e49`,
Qwen1792/DeepSeek1344 captured replays, routed setup/hold/pulse pass and14
bus-skew passes. Actual files were re-read at this checkpoint.

`qualification.json` and `experiment.json` retain `board_tested=false` from
the export/pre-board stage. Later actual board/model evidence is separate;
those historical records are not rewritten to claim later acceptance.
Physical source`fa8d586c533398c2ed31a66bf5ef022d1d6d5975`, model host
runtimes`e8ff17ed`/`a5374b15` and current audit tools are distinct pins.

## Recent evidence delivery check

After all six prefix-context and eight prompt pairs completed,20 checksum
manifests covering125 files in the context/prompt evidence and driver directories
were independently checked against file contents and Git tracking. All passed.
This checks archival integrity, not hardware identity or additional model quality.
The main and standard-attention READMEs now point to the completed prefix-context
and prompt board evidence while retaining separate fixed runtime/image pins.

The subsequent Llama/generation archive check validates32 checksum manifests,
178 file contents and their Git tracking. [Check record](evidence/llama-generate-integrity01/review.json).
This includes the new1024 full-only evidence; it does not turn that result into
a paired pass or provide any additional model/physical validation.

## Llama host regression

After the Llama model lock, explicit layer/dimension budgets and fixed-date chat
tokenization changes, the complete host suite passed111 tests in14.898s.
[Result](evidence/llama-host-regression01/review.json). This includes software
protocol/emulation, saved-evidence corruption and POSIX interruption tests;
it does not add physical reset/quiescence evidence or a new routed design.

The complete current host suite at9482357c now passes127 tests in14.146s,
including the subsequently added saved-generation auditor. [Full regression](evidence/host-regression-9482357c/review.json).
This supersedes the124-test count for current host code only; the running
a5374b15/e8ff17ed model archives retain their original source pins and evidence.
