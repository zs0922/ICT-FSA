# Exception and reset acceptance boundary

This is a coverage map, not a new test result or permission to reset live hardware.
The current PV bank-swap package is
`f91a08048b77b3cb80e990ae33dea1c6dc8cbb936591f8a363c4fb45f30b2e49`.
Full-board setup/hold/pulse and bus-skew checks pass, and the experimental image
is exported. CDC/reset assumptions have a bounded experimental review; actual
standard-attention board recovery and production reset/retrain closure remain pending.

| Condition | Verified behavior and evidence | Limit / next acceptance |
|---|---|---|
| Invalid dimension or physical aperture | Current whole-core run rejects before memory admission; sticky ERROR, no DONE. `test_axi_control_attention.cpp`, `evidence/pv-bank-swap-core` | This covers the tested descriptors, not arbitrary physical bus corruption |
| BRESP failure | Current core suppresses successful completion and retains sticky fault; failed-job memory side effects are excluded from successful output counts | Writes are not rolled back; output is invalid even when data was already written |
| Wrong final BID | Current core rejects success; standalone write-ID guard covers AW-before-W, W-before-AW, same-edge AW/WLAST/B and later legitimate response drain | End-to-end wrong-BID fixture deliberately leaves the true response outstanding; it does not prove recovery by resetting the core alone |
| Unexpected generated-fabric RID/BID | Exact UserYanker assertion-enabled tests detect unowned response IDs; normal traffic covers all20 negotiated IDs | Assertion is not synthesized recovery. An incorrect ID belonging to another live owner may escape this check. See `nm37-response-ownership-review.md` |
| PV reset during arithmetic/output prefetch | Current PV unit passes121 resets, including85 arithmetic-phase and3 prefetch restarts; fresh work overwrites needed bank contents and does not expose invalid history | Local PV unit reset does not establish bus or whole-board reset safety. See `evidence/pv-bank-swap-unit` |
| Generated independent-clock startup | Current generated fixture gates traffic until startup completes;119 blocked checks and concurrent synthetic XDMA traffic pass | Digital phase simulation does not establish metastability/analog CDC. See `evidence/pv-bank-swap-startup` |
| Repeated calls without reset | Current whole core and128-tile,1024-KV prefill-tail/decode test retain correct recurrence across consecutive jobs | Not full1024-query prefill. Actual short Qwen/DeepSeek model trajectories now also complete without reset; see board-results-151.md and `evidence/pv-bank-swap-long-context` |
| Host timeout or transport failure | `test_mmio.py` verifies poison, retained in-flight task, no ACK/retry and no later submit; `test_xdma_transport.py` covers short I/O; cache/backend tests retain poisoned state | File-backed/emulated tests cannot validate real PCIe ordering, SIGBUS handling or device quiescence |
| Coordinated reset with outstanding work | Generated UserYanker fixture resets both master metadata and behavioral slave responses, then accepts new transactions | This is a component test with coordinated reset, not proof of an NM37/HBM runtime-reset sequence |

## Recovery contract for the first board acceptance

1. Before a task, verify the actual operator-programmed image, device/BDF mapping,
   exclusive workspace and clean SA01 capability/version/idle state. File SHA256
   and ABI registers alone do not authenticate the loaded image.
2. On timeout, short DMA transfer, protocol fault or numerical failure, preserve
   the result directory and phase/accounting records. Do not retry, ACK away an
   error, reuse the allocated workspace or silently run attention on CPU.
3. Closing a process/file descriptor does not cancel AXI traffic. Do not issue a
   local core reset while HBM/fabric transactions may remain outstanding.
4. Recovery needs a separately validated coordinated board/fabric/HBM sequence.
   Until that exists, stop hardware submission and report the failed session;
   operator reinitialization/programming remains outside automatic runners.
5. A fresh session after recovery must repeat capability/idle checks and a small
   reference-checked attention task before model execution. The operator has loaded the candidate; the initial reference-checked board gate and actual model trajectories passed. Reinitialization after a real fault is still unverified.

The software entry is documented in [pretrained-board-runner.md](pretrained-board-runner.md).
No new reset path, RTL exception or automatic programming is introduced here.
Historical reviews describe their checkpoint; the current candidate's numerical
passes do not retroactively upgrade those reviews to physical recovery acceptance.

## Prepared-GQA host fault coverage

`test_grouped_faults.py` injects six faults on the third head, after two successful
heads and reuse of invocation-local K/V preparations: upload failure, descriptor
shadow write failure, timeout, sticky endpoint error, wrong completed job ID and
short output readback. It confirms no fourth head executes, no partial grouped
result returns, the backend is poisoned and the Python lock is released. Both
subsequent grouped and single-head calls fail without any further transport I/O.
Timeout/error/wrong-ID retain the in-flight third job and do not ACK it. A short
readback occurs after successful completion ACK; software still forbids reuse.

All six subcases passed using software transport emulation and a deterministic
clock. They do not inject real PCIe faults, prove cancellation or establish board
quiescence. No real board reset was performed. Current performance experiments
continue on the unchanged image; coordinated HBM/fabric reset and PCIe retraining
remain unaccepted physical steps, not silently waived.

## Model adapter fail-closed checks

`test_adapter_rejection.py` verifies12 unsupported cases before backend dispatch:
padding, visible future positions, additive bias, NaN mask, missing explicit mask,
nonstandard scale, sliding window, dropout, requested attention weights, FP16
conversion overflow, training mode and enabled autograd. Every rejection poisons
the adapter and a later valid call is rejected without invoking the backend.

A separate injected backend I/O error confirms propagation, no retry/fallback,
poison retention across re-entry, and cleanup of the temporary Transformers
attention registry entry/configuration when the context exits through an error.
No model KV-cache rollback is claimed; callers must discard a failed generation
session. Restoring dispatch configuration does not make its cache safe to reuse.

Verified locally with Transformers4.51.3:

```bash
PYTHONPATH=examples/standard_attention "$FSA_PYTHON" -m unittest test_adapter_rejection -v
```

Two tests passed (12 semantic-rejection subcases plus transport-failure lifecycle).
This is software fault injection with a counting backend, not physical recovery
or model accuracy acceptance. It does not modify the frozen running candidate.

## Catchable Python interruptions

A local audit found that `except Exception` did not contain `KeyboardInterrupt`
or `SystemExit`. If a caller caught one of these after partial DMA/START and
reused the object, the software poison contract could be bypassed. I/O, descriptor,
backend and model-adapter guards now catch `BaseException`, poison the session
and immediately re-raise the same interruption. Runners/benchmark records also
retain failure status instead of leaving a `running` summary. No signal handler,
reset, retry, cancellation, or fallback is added.

Fault injection covers the third GQA head after two successful heads: upload,
shadow write, accepted START, status polling and output readback, with both
KeyboardInterrupt and SystemExit. Subsequent grouped/single calls issue no I/O;
in-flight identities survive START/poll interruptions; adapter registry cleanup
does not unpoison the model session. File-backed read/write interruptions poison
the transport. The board runner saves failure and the benchmark stops at the
interrupted sample. The regression fails against pre-fix sourcee4635294 and all105
current software tests pass; see [before/after evidence](evidence/host-interruption01).

This is synchronous software fault injection, not a real-signal timing proof.
SIGKILL, default SIGTERM, SIGBUS, power loss and process termination can prevent
Python cleanup/log writing entirely. An interrupted process or closed descriptor
still does not establish hardware quiescence. Physical coordinated recovery is
unverified and remains required before reusing a faulted device/workspace. The
running frozen151 context suite was not updated; this fix is for the next separately
pinned runtime, with normal-path regression and board checks before adoption.


## Actual POSIX SIGINT delivery in an isolated software process

`test_posix_interrupt.py` starts ten independent children: five third-head
transport boundaries (upload, shadow write, accepted START, status poll, output
readback), with full and causal-prefix schedules. After two completed emulated
heads the child announces a bounded pause; the parent sends actual `SIGINT` via
`os.kill`. Default Python SIGINT handling raises `KeyboardInterrupt` inside the
call chain. The child verifies poison, released Python lock, expected START count,
retained in-flight job for START/poll, and zero subsequent transport operations
when both grouped and single-head calls are attempted.

All ten subcases pass with the current cb5c4d3f runtime behavior. The exact same
test against isolated e4635294 source fails all ten at the poison assertion,
confirming that the test detects the repaired behavior rather than merely
observing signal delivery. [Before/after logs and source hashes](evidence/posix-interrupt01/review.json)
are retained. No running151 source or FPGA state was changed.

This closes a real-signal **software containment** gap at controlled Python
boundaries. The transport is emulated and its pause is `time.sleep`; it is not
signal injection into a live XDMA syscall or MMIO access. It establishes neither
physical DMA cancellation nor safety after SIGKILL, SIGBUS, default SIGTERM,
power loss or loss of PCIe connectivity. Those physical recovery steps remain
unverified; closing the child or releasing a lock does not release a faulted
board workspace for reuse.
