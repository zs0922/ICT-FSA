# Dimension-sliced score datapath proposal

Status: block-level CPU specification and standalone mask RTL validated;
production Chisel integration is NOT implemented. Do not run a standard model
against the old image or claim this prototype is a new FPGA backend.

## Additional source findings

`sa/SystolicArray.scala` sets bottom_in.bits to accType.zero. Upward MACs thus
cannot currently seed a new dimension slice with an old score partial sum.
`sa/CMP.scala` uses `ev.viewEasA(ev.cvtAtoE(io.d_input.bits))` for its bypass.
Reusing that bypass to preserve partial dot products would round to element
precision between dimension slices. PE resident state is also element type.
A new score storage/readback path is required; merely extending cycle counts
or loading d64 tiles into the d16 stationary instruction is not sufficient.

## Proposed transaction boundaries (not assigned ISA opcodes yet)

* SCORE_BEGIN: clear one logical 16-query x 16-key FP32 partial-sum tile.
* SCORE_ACCUM: load a 16-dimensional Q slice and matching K slice; accumulate
  its dot-product contribution without updating CMP maxima or evaluating EXP2.
  Repeat four times for d64, eight for d128.
* SCORE_FINALIZE: apply dimension-correct scale and position validity, update
  online maximum/normalizer once for this KV tile. Must preserve original d16
  rounding/scale behavior in legacy mode; new arithmetic requires its own
  PyEasyFloat reference rather than assuming algebraic equivalence is bitwise.
* VALUE_ACCUM: reuse the finalized probability tile across d/16 V output slices,
  rescaling each output slice with the same online alpha exactly once.
* OUTPUT_NORMALIZE: divide all output slices by the final normalizer after all
  visible KV tiles, then use the existing safe store/fence completion boundary.

The score tile requires 16*16*4=1024 bytes. For d64, the FP32 running numerator
requires 16*64*4=4096 bytes; row maxima and denominators add 128 bytes. These are
logical payloads, NOT predicted BRAM counts. Ports, lane order, double buffering
and routing must be designed and measured. Existing accRAM is shared with other
operations: do not reserve space without compiler allocation and hazard rules.
A conservative candidate is dedicated banked score storage and a phased schedule;
PE arithmetic pipeline depth stays unchanged. Comparator input mux/return path,
read-modify-write latency and probability residency remain integration tasks.

## Executable block specification

`examples/standard_attention/tiled.py` computes dimension slices before softmax,
keeps score tiles <=256 elements, and uses online maximum/denominator/numerator
updates across KV blocks. Invalid entries have zero probability. Empty rows avoid
inf-inf and return zero. GQA maps contiguous Q-head groups to shared KV heads.
This is CPU FP32, not cycle accurate and not EasyFloat bit accurate.

24 cases cover d16/64/128, prefill, chunked prefill, single-row decode, odd tails,
GQA and empty KV rows; compare to the dense semantic oracle. Additional cases
exercise dimension cancellation and a large online maximum change.

```bash
python examples/standard_attention/test_reference.py
python examples/standard_attention/test_tiled.py
```

## Mask RTL prototype

`prototypes/standard_attention/position_mask.sv` emits 16 key-valid bits for one
absolute query position. Supports causal/noncausal, invalid query rows, KV prefix
length and nonaligned key base. Extended addition prevents position overflow.
It does not substitute score values or implement softmax, and is not yet wired
into the production array. The eventual mask must travel with the score token;
using live descriptor values after the descriptor advances is incorrect.

Reproduce outside the source tree:

```bash
MASK_BUILD=$(mktemp -d /tmp/fsa-position-mask.XXXXXX)
verilator --cc --exe --build -Wno-fatal --top-module position_mask \
  --Mdir "$MASK_BUILD" prototypes/standard_attention/position_mask.sv \
  "$PWD/prototypes/standard_attention/test_mask.cpp"
"$MASK_BUILD/Vposition_mask"
```

Verification enumerates small position/length boundaries, both mask modes and
query-valid values, plus deterministic random and UINT32_MAX overflow cases.
No device access, image programming or production timing change is involved.

Observed result: `PASS: 1160016 position-mask vectors` with local Verilator.
CPU validation: 5 dense-reference tests (27 SDPA cases) and 3 tiled-reference
methods (24 parameterized cases plus cancellation/rescale) passed.

## Third checkpoint: partial-score storage handshake prototype

`prototypes/standard_attention/score_tile.sv` stores 256 FP32 bit patterns.
Input order is 256 entries for each dimension slice; accepted slice counts are
1/4/8. The first slice overwrites every entry. Later slices submit old+new operands
to an external FP32 adder and commit only on a sum handshake. Final output is
blocked until every slice has retired. Output order is 0..255; backpressure keeps
payload/index stable. A new tile starts only after all outputs are consumed.

The C++ testbench models the adder with host float addition and 1..8 cycle delayed
responses. It checks 18 back-to-back tiles plus reset/reuse: 4864 output words,
15360 adder requests, 126940 cycles. It covers input gaps, request/output stalls,
invalid slice-count rejection, finalization order and partially initialized reset.
This validates data retention/protocol, NOT the actual EasyFloat adder. Special
values, real arithmetic rounding and reset during an outstanding real arithmetic
operation require integration tests. Reset must flush the external adder too;
the current single-outstanding protocol has no transaction epoch tags.

The scalar, asynchronous-read array is a correctness prototype. It does NOT prove
BRAM inference, area, timing or adequate throughput. Production array outputs are
not backpressurable: integration requires reserved capture space for a complete
issued wavefront, and either lane banking or a capture FIFO plus serialized drain.
Do not connect in_ready directly to the fixed-latency PE controls. A production
16-lane accumulator and synchronous-memory schedule remain to be implemented.

Run all checkpoint tests with the selected PyTorch Python environment:

```bash
export FSA_TEST_PYTHON=/absolute/path/to/python
bash prototypes/standard_attention/run_tests.sh
```

This runner creates a fresh temporary result directory and saves build/test logs.
It performs no network access, device access, programming or production build.

## Fourth checkpoint: reserved wavefront capture and 16 score banks

`score_capture.sv` reserves a 16-beat, 16-lane capture buffer before a scheduler
may launch a slice. `capture_valid` has no ready: once reserved, all 256 words fit
regardless of downstream adder stalls. First data must arrive AFTER reservation.
The prototype assumes lanes already aligned and each beat holds 16 scores;
actual score traversal/lane orientation requires a production mapping test.

After capture, data drains to sixteen independent 16-entry score banks. Each bank
retains FP32 bit patterns and has its own adder handshake; shared row advancement
waits for all banks. A subsequent capture can overlap the final pending additions
of the previous slice, but its drain waits until the banks can accept it. Final
output is sixteen complete vector beats and supports output backpressure.
The capture and score payloads each occupy 1024 logical bytes (2048 total), before
pending operands/control. This is not a synthesis area/BRAM inference claim.

Reservation is mandatory: data received outside the capture phase sets sticky
`protocol_error`. The diagnostic is cleared by reset. Malformed traffic must cause
the eventual system supervisor to abort; this prototype does not implement board
recovery or silently reinterpret unexpected beats. Reset must flush upstream and
external arithmetic together, as in the scalar prototype.

Validated 12 successive d16/d64/d128 tiles: 3072 banked output words and 10240
independent external additions over 12874 test cycles. The driver sends every
wavefront as 16 uninterrupted beats, holds adders stalled initially, then varies
ready/response latency independently per lane. It also checks output backpressure,
row/lane ordering and unsolicited-data diagnostics. Existing scalar test still
covers 4864 words after parameterizing its bank depth. These cycle counts describe
test stimuli, not a performance estimate for production FSA.

Run `prototypes/standard_attention/run_tests.sh` for all current checks. The real
EasyFloat adder, score extraction from the mesh before CMP quantization, Chisel
integration, masked online softmax and model execution are still outstanding.

## Query-lane mask adapter

`score_lane_mask.sv` adapts causal/tail validity to capture's lane=query,
beat=key layout. It is distinct from `position_mask.sv` (one query, many keys).
`query_base` is an absolute position; `query_end` is the exclusive absolute end
of valid query positions, not the count of queries in this invocation. For a
single decode query at position64 use base64/end65, not end1. Key positions are
absolute from zero and bounded by `kv_length`. Extended query addition rejects
32-bit wraparound. Descriptor latching/ownership remains the integrating caller's
responsibility. Standalone simulation passes 245922 vectors including query/key
tails, both causal modes, decode and UINT32_MAX boundaries. This adapter alone
does not implement masked softmax or validate the physical mesh orientation.
