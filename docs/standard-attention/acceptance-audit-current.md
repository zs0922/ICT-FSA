# Current acceptance audit: goal remains incomplete

Updated after the six-case prepared-GQA comparison, six full-grid long-context
checks, four Qwen/DeepSeek causal-prefix repeated pairs and both Llama Instruct
repeated pairs. The first32-input/16-output Llama generation pair also passes;
chat16-output and256/512/1024 contexts are running/queued. Historical pre-board absence claims are
superseded by the actual evidence below. No new image was programmed by the agent.

| Requirement | Authoritative evidence | Current verdict and remaining scope |
|---|---|---|
| Standard attention semantics | Current unit/core/startup/1024-KV recurrence, complete Qwen1792/DeepSeek1344 captured-input RTL replays, independent FP64 tile checks; eight actual board cases | Verified within documented numeric/FTZ domain, causal prefill/decode, dimensions16/64/128 and tested tails. Not arbitrary mask or unrestricted numerical-domain support |
| Exceptions and reset | `exception-reset-coverage.md`, current core and121 PV reset scenarios, generated PCIe/ResetWrangler simulations, six prepared-GQA fault injections, and `evidence/posix-interrupt01` real SIGINT tests | Digital/component and host poison behavior verified, including ten real SIGINT cases with emulated transport. This does not verify interruption of actual DMA/MMIO. Physical transport faults, outstanding-DMA quiescence, coordinated recovery and PCIe/HBM retraining unverified. No automatic reset authorized or performed |
| Whole-board implementation | `evidence/pv-bank-swap-bitstream-export`: routed setup/hold/pulse, route, DRC,14 bus-skew checks, bounded CDC review and successful bitgen | Experimental physical gate passes; the same image is operator-loaded and has actual numerical board evidence. Production CDC/reset assumptions remain explicit |
| Actual model integration | `board-results-151.md`, `expanded-baseline.md`; pinned Qwen3-0.6B and DeepSeek-R1-Distill-Qwen-1.5B weights, teacher-forced saved logits and free generation | Actual FPGA outputs feed model computation, with dispatch/completion records and no hidden fallback. User-provided Llama-3.2-1B-Instruct passes6/32/128 input and fixed-date chat full/prefix trajectories; both32/128 repeated Llama performance pairs pass independent review |
| Numerical acceptance | Six completed cases, all60 measured CPU/FPGA pairs token-matching; independently rechecked saved same-context logits and source hashes | Tested short,32 and128-token inputs with8/16 fixed generated tokens; Both models’256→4,512→4 and1024→4 also independently pass (context-extension.md). Limited workload agreement is not broad model-quality acceptance; broader prompts and longer contexts remain |
| Performance baseline | `evidence/expanded-baseline-complete01/summary.csv` and per-case raw compressed samples | Complete frozen baseline with10 measured requests/backend,3 warmups and separate cold requests. FPGA path slower than CPU in all six cases. TTFT,ITL,TPOT,request latency,throughput and stage costs retained; no hardware cycle/bubble measurement |
| Host optimization acceptance | Candidate255c05b1 vectorized layout and invocation-local GQA preparation reuse; `evidence/prepared-gqa-board-attention01` | Eight actual attention cases pass; matched six-case candidate model measurement completed and retained for further experimental use; see prepared-gqa-acceptance.md. All observed request medians improve, with explicit CPU drift and slower-than-CPU limits |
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

1. Six-case candidate matrix and strict comparison completed; retention is limited
   to the tested experimental scope. Preserve both versions and the full report.
2. Extend model numerical/quality and context coverage with explicit scope and
   cost budgeting. Both models’256/512/1024 saved trajectories now pass independent review; diverse-prompt software passes remain separate
   from the now completed eight-pair board prompt coverage. Neither replaces broad model-quality tests.
3. User provided Llama-3.2-1B-Instruct (distinct from the original base target).
   First actual6/32/128-input FPGA pairs pass; see [Llama acceptance](llama-instruct-acceptance.md).
   Fixed-date chat now passes; both32/128 repeated performance pairs pass; longer decode and larger contexts remain to validate.
4. Develop and verify a coordinated recovery procedure before any real physical
   fault/reset experiment. Preserve the explicit unverified boundary meanwhile;
   do not infer cancellation from process exit or reset only the compute core.
5. Publish final local evidence/README updates without pushing or replacing old
   artifacts. The full objective is not complete at this checkpoint.

## Recent evidence delivery check

After all six prefix-context and eight prompt pairs completed,20 checksum
manifests covering125 files in the context/prompt evidence and driver directories
were independently checked against file contents and Git tracking. All passed.
This checks archival integrity, not hardware identity or additional model quality.
The main and standard-attention READMEs now point to the completed prefix-context
and prompt board evidence while retaining separate fixed runtime/image pins.

## Llama host regression

After the Llama model lock, explicit layer/dimension budgets and fixed-date chat
tokenization changes, the complete host suite passed111 tests in14.898s.
[Result](evidence/llama-host-regression01/review.json). This includes software
protocol/emulation, saved-evidence corruption and POSIX interruption tests;
it does not add physical reset/quiescence evidence or a new routed design.
