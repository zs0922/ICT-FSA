# Real MMIO-to-attention runtime contract

Baseline: `66768447`. The previous checkpoint separately accepted the AXI-Lite
frontend and datapath, and structurally linted their connection. This gate runs
the real `mmio_shared_attention` top: AXI-Lite descriptor writes and START feed
the real shared-memory Q/K/V readers, attention arithmetic and output writer.
No control-only core stub or direct descriptor/command injection may substitute
for that path. The quantitative run results and frozen artifact hashes belong
to the runtime checkpoint review/evidence.

## Submission and success criteria

Each test job is submitted by actual AXI-Lite AW/W/B transactions: fill all 26
shadow words, then write START. Scalar, 64-bit low/high and flag packing follow
[the MMIO map](mmio-contract.md). Descriptor acceptance, SRAM preload and arithmetic
commands are internal hardware responsibilities. The testbench provides only
AXI-Lite traffic, backing memory responses and required reset/flush sequencing.

A successful bus response to START means only submission. The runtime test must
poll STATUS over actual AXI-Lite AR/R transactions and accept success only when
DONE is set and BUSY/PENDING/ERROR are clear. COMPLETED_JOB must match the submitted
ID. ACK must succeed and clear the completion before subsequent submission.
Top-level datapath `tile_done` or internal signal observations are not substitutes
for this software-visible completion protocol.

For a final tile, the model must have received the full expected output and
handshaken the final successful B response before DONE becomes usable. A memory
write that occurred before a later error is a side effect of a failed job, not
a successful output. Nonfinal tiles commit online history but must issue no
output writes. History used by the reference advances only after successful
completion of that tile; neither START nor an intermediate arithmetic event
commits the reference context.

## Numerical and memory evidence

Inputs are explicitly packed FP16 Q/K and feature-major FP32 V. The expected
answer must be calculated independently from these generated input values,
not reconstructed from the DUT output or a copy of the same output-memory buffer.
An oracle can reproduce the established reverse-row per-slice FP32 FMA order,
ordered slice accumulation, scale/mask, PWL64 online statistics, PV accumulation
and reciprocal refinement. A true-exponential reference over the same rounded
scores measures approximation error separately from transport correctness; it
is not a claim of full-precision Torch equivalence.

Compare the actual bytes accepted on output AXI W against that independent
answer, and preserve the output capture when useful. Cover supported dimensions
16/64/128, meaningful masks/padding, continuation and independent Q/K versus V
dimensions. Coverage must be stated exactly: a fixed 16-query block over many
KV tiles is not a complete sequence-wide Transformer inference.

The shared memory model must check burst address/length/size, local RID ownership,
backpressure stability and response handshakes. On each accepted response edge,
update the model's RTL-facing VALID consistently before inspecting post-edge
combinational fault state; do not leave a retired last R beat asserted as a
new ownerless response. Stalled VALID/payload remain stable. No hardware error
mask is permitted to compensate for a testbench scheduling issue.

## Fault and recovery requirements

Invalid descriptors must yield ERROR without memory activity. Memory response
faults and write-response faults must not publish DONE as success; partial output
must be discarded. Error ACK must not pretend to reset hardware. Recovery uses
external reset only after accepted transactions drain or a coordinated fabric
reset, followed by the required 96-cycle invalid mesh flush. Timeout is a failure,
not proof that memory ownership can be released. Error tests must track successful
task/output counts separately from failed transactions and partial side effects.

## Scope

This remains RTL simulation of an isolated control/data-plane subsystem. It does
not create a production BAR address, integrate XDMA/legacy DMA/IFETCH routing,
resolve board CDC/reset, synthesize/place/route hardware, or generate a bitstream.
The Python host client's abstract ordered transport is separately tested; a
C++ AXI-Lite runtime is not evidence of Python driving real hardware. Real model
execution, allocation lifetime and production memory ownership remain later gates.

## Independent first-capture reference

`examples/standard_attention/verify_mmio_attention.py` checks the first successful
captured job with a second, stronger reference: explicitly decoded little-endian
input FP32 values are promoted to FP64, then evaluated with direct `Q @ K.T /
sqrt(d)`, true-exponential masked softmax and `P @ V`. Fully masked query rows
produce zero. The actual feature-major output-memory bytes are decoded into
query-major output and compared using the existing mixed-error limit 0.002.
This reference neither reuses the PWL constants nor copies the C++ expected
output. It checks one captured tile only; the other runtime cases use the C++
independent sliced-FP32/PWL/reciprocal oracle. It is offline validation, not
Torch executing a model through hardware and not a software fallback.

## Runtime source-review findings

The initial runtime source uses real AXI-Lite transactions for all descriptor
words, START, STATUS polling, completed-ID reads and ACK. Its C++ expected values
are independently computed from generated Q/K/V, while comparison consumes
accepted AXI W data. Successful tile/final-job counters are updated only through
the success path; the invalid descriptor and final-B failure paths do not call
that completion routine. The final-B fixture intentionally checks the case where
all output bytes have reached memory but completion must still report ERROR.

Independent review led to two fixture-strengthening checks now present: enforce final-B
completion as soon as a DONE STATUS read is first captured, before further ID
reads or deliberate response stalls can hide an early-DONE bug; and avoid
inserting default words into the memory map while preparing idle R payloads,
which could weaken the address-presence check. The revised test checks write completion before its response-stall loop and uses
`find` only when an R beat is pending. These are verification changes,
not hardware relaxations. Fresh frozen-source results must include the final
fixture version.
