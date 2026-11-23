# Integrated controller → score finalization review

This checkpoint connects the actual SRAM/controller/PE score path to the
previously isolated natural-score scale, causal/padding mask and tile maximum.
It is a prototype simulation boundary, not production attention or a board image.

## Transaction ownership

A descriptor carries head dimension and absolute query/key positions. Supported
head dimensions 16/64/128 select 1/4/8 ordered physical dimension slices. The same
accepted descriptor must own both dot accumulation and finalization: changing
live input pins after begin must not alter the task. A full 16×16 FP32 dot tile
must finish accumulation before scale is applied once.

The inner dot capture releases ownership after handing its last score beat to
the finalizer. That is **not task completion**. The outer owner must keep busy,
reject another begin and prevent SRAM overwrite until the final masked score
beat is accepted by the consumer. Data, indices, keep bits and tile maxima must
remain stable under backpressure. Errors are sticky and block further work until
reset; an error must never be represented as successful completion.

## Arithmetic provenance

Controller/mesh and scale arithmetic are elaborated together from current
EasyFloat sources. Separately generated files named `FMA` must not be concatenated:
the mesh contains FP16-input and FP32-input variants, and generated suffixes do
not establish a stable arithmetic interface. A uniquely named scale wrapper
provides the FP32 interface while unified elaboration resolves shared definitions.
The standalone finalizer remains separately testable.

## Acceptance boundary

The integrated test must retain independently scheduled SRAM and PE wavefront
checks, raw/aligned dot comparisons and ordered FP32 slice addition. Final outputs
are checked against a separately computed scale, absolute-position keep predicate
and per-query maximum over kept keys only. Empty rows have max_valid=0, not a
zero participating in a later softmax maximum.

This does not exercise production DMA, frontend instruction decoding or semaphore
scheduling. Natural-score scaling is not EXP2 conversion. Online maximum across
key tiles, exponentiation, denominator, PV accumulation and normalization remain
future work. No standard model, FPGA timing/frequency or board correctness follows
from passing this simulation. PE arithmetic pipeline and deployed images stay
unchanged.

## Findings fixed before acceptance

* Invalid head dimension originally made capture refuse begin forever, preventing
  finalizer diagnostics. A safe placeholder slice count now allows atomic begin
  to reach the finalizer, which reports a sticky descriptor fault before any
  command can be admitted.
* Unified elaboration removes unused clock/reset ports on the combinational scale
  wrapper. The first compile failed because the SV wrapper still connected them.
  The integrated branch now connects only the actual arithmetic ports; the
  standalone branch keeps its original generated-top interface.

Only startup/idle-fault reset is covered by the integrated test, not reset during
in-flight computation. Numeric-domain faults are tested at the standalone stage,
not injected through PE operands in this integrated fixture.

## Results

Frozen-source root acceptance `/tmp/fsa-controller-finalize.6hd2X4` exited 0.
The current-source hash check passed after simulation. Evidence is archived in
[the checkpoint manifest](evidence/controller-finalize-checkpoint/manifest.json).

| Check | Accepted count |
|---|---:|
| Tiles (d16/d64/d128) | 23 |
| Controller commands | 192 |
| Full-row writes / SRAM reads | 3,072 / 3,072 |
| SRAM data / PE wavefront comparisons | 49,152 / 49,152 |
| Raw / aligned score comparisons | 24,576 / 24,576 |
| Final scaled/masked score words | 5,888 |
| Actual FP32 slice additions | 18,688 |
| Maximum word checks, including stalls | 15,968 |
| Descriptor poisoning cases | 23 |
| Blocked pending-response / output cycles | 1,200 / 998 |
| No-credit / invalid-descriptor rejections | 23 / 4 |
| Completion pulses | 23 |

The 18,470 fixture cycles include preload, forced stalls and reset/drain. They
are not a hardware attention latency measurement. Independently rerunning the
standalone finalizer with the final source passed 92 tiles, 23,552 score words and
15 rejected transactions (`/tmp/fsa-score-finalize.uI2dDq`, exit 0, hashes passed).
The earlier interface compile failure is retained as diagnostic evidence, not
counted as acceptance.
