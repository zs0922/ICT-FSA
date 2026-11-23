# Production mesh → standard-attention integration contract

Status: integration contracts plus a direct-drive mesh verification checkpoint.
Full production-controller and softmax integration is not implemented.
The initial source audit used `01869704`; checkpoint `973040a5` subsequently
verified lane/query, beat/key and direct-drive timing against the elaborated mesh.
The plan-relative SRAM/controller timing below still requires a full-path test.
The ISA and existing board image remain unchanged.

## 1. What the existing mesh actually emits

Read together: `generators/fsa/python/main.py`, `fsa/kernel.py`, and Scala
`FSA.scala`, `InputDelayer.scala`, `ControlGen.scala`, `ExecutionPlan.scala`,
`sa/SystolicArray.scala`, `sa/PE.scala`, `sa/CMP.scala`, `Accumulator.scala`.

There are three different axes in the mesh; treating its row as a query row is
incorrect during dot products:

* While Q is stationary, PE row r is feature dimension r and PE column c is query c.
* K read beat j is key j. Dot products accumulate bottom → top, not toward acc_out.
* After scores have circulated through CMP and are resident for PV, PE row r
  holds key `R-1-r` and column c still denotes query c.

The column identity assumes the existing software convention:
`Q_tile_rev = Q_tile.reverse(dim=0)` followed by `mx_load_stationary`.
Each load exchanges the incoming value with the resident PE value; after C reads,
column c contains read number C-1-c. Reversing the Q read order cancels this reversal.
New code must preserve that convention or explicitly reverse its lane metadata.
K uses `(revInput, revOutput, delayOutput)=(true,true,true)`: the two reversals
preserve feature index r and produce delay `(R-1-r)*d`, where `d=1+peLatency`.
V transpose reads use `(true,false,true)`, matching the reversed resident key axis.

The precision-preserving capture point is **`cmp_in` in SystolicArray**, namely
`pipe_no_reset(col.head.io.u_output)`, before it enters CMP. It is already one
registered accumulator-type value per column. `io.acc_out` instead captures the
bottom PE's downward output; it is the existing sum/PV path, not the raw QK score
path. CMP's `downCastDIn = viewEasA(cvtAtoE(d_input.bits))` is too late for retaining
FP32 dimension-slice partial sums.

### Source-derived timing, to be checked with tagged RTL traces

Use plan-relative time, excluding the common controller output register. Let
`Ls=spadLatency`, `d=1+peLatency`, `U=Ls+R*d`. The schedule already programs CMP UPDATE
at U for R consecutive cycles, with one-cycle horizontal control skew per column.
For score beat j and physical column c, the predicted pre-CMP arrival is:

```
arrival(j,c) = U + j + c
payload(j,c) = sum over r of Q[query=c, feature=r] * K[key=j, feature=r]
```

For the current R=C=16, Ls=2, d=2 profile, U=34; lane c's first score is at 34+c.
Adding `C-1-c` cycles of delay **to both data and valid** aligns all lanes:

```
aligned_arrival(j) = U + C - 1 + j = 49+j  (j=0..15)
capture_bits[32*c +: 32] = score(query=c, key=j)
```

Thus the present score_capture prototype's `out_index` denotes **key index**, and
its bank/lane denotes **query index** under this contract. Its generic 'row' names
must not be interpreted as query rows. Mask metadata must use query_base+c and
key_base+out_index. A mask generator producing all key bits for one query needs
an explicit transpose/index adaptation, not a direct vector wire.

Do not reuse the existing bottom OutputDelayer's unqualified payload as valid.
Provide a separate top-score alignment path, retaining column order, and pipeline
valid identically. Gate raw upward output with a score-only issue token; other
commands can also emit upward traffic. Assert every aligned lane has the same
valid and that exactly R beats arrive per reserved slice. Keep a tag with tile,
head, slice, query/key bases and valid lengths across the fixed-latency wavefront.

## 2. A dot-only command is necessary

ATTENTION_SCORE_COMPUTE currently fuses K streaming, CMP max update, down-cast score
reload, max subtraction, scale, EXP2, denominator accumulation and alpha generation.
Running it four times and adding results cannot implement d64 attention.

Proposed SCORE_ACCUM command:

1. Reserve the entire capture wavefront before admitting the matrix command.
2. Load stationary Q feature slice using the existing reversal convention.
3. Issue K scratchpad reads, upward MAC and horizontal forwarding using existing
   Ls/d geometry, with bottom seed zero and no resident updates.
4. Capture all pre-CMP scores; do NOT issue CMP UPDATE, downward score reload,
   subtraction, EXP2, or denominator/accumulator writes in this command.
5. Add its FP32 tile into score banks; first slice overwrites, later slices add.
6. Do not declare the tile final until every adder response has retired.

No PE pipeline-depth change is needed for this proposal, but that is not a timing
closure claim. Real EasyFloat partial-dot semantics and FP32 inter-slice addition
must define the reference; they need not match a single d64 fused accumulation
bitwise. Bottom zero is sufficient for this capture-and-add design: **an FP32 seed
injection into the mesh is an alternative, not required in addition to the banks**.

Control plumbing must include a new execution-plan/opcode or descriptor operation,
`MatrixControllerIO` completion/credit handshake, FSA capture integration, and ISA
Python encoding. A fixed `computeDone` based only on current PE controls can expire
before aligned capture and stalled addition retire. Account for that explicitly.
The existing early SRAM semaphore release may remain a read-consumed event; it
must not be confused with score-tile completion. Initially use whole-tile barriers
and disallow overlapping score/finalize/value commands; optimize overlap later.

## 3. Finalization cannot be a blind CMP replay

After all dimension slices, final scores must update online maximum exactly once
per KV tile. Existing CMP UPDATE also returns a down-cast score into the PE. To
reuse that path, introduce a mux selecting finalized FP32 score replay vs legacy
mesh output, with corresponding valid/control and fixed lane skew restored. A
capture output with backpressure must first reserve/rebuffer the complete replay;
never stall the legacy fixed-latency CMP/PE wave after it is launched.

Invalid (causal/tail) entries must be excluded from max and exponent sum. Merely
replacing them with the `minimum` (-infinity) sentinel and passing them through subtraction/EXP2
is insufficient, particularly for a completely masked row where `-inf - (-inf)` is undefined. Carry validity into
max, probability generation, denominator, and numerator; invalid probabilities
must be exactly zero. Define the empty-row state explicitly to avoid inf-inf,
zero reciprocal, or stale maxima. This is new production logic, not supplied by
position_mask.sv alone.

Scale has **two** production sites:

* FSA.scala: scratchpad constant `elemType.attentionScale(SA_ROWS)` for score exp.
* Accumulator.scala: `accType.attentionScale(rows)` for old/new max alpha.

Both currently depend on physical R. Updating only the first breaks online
rescaling. Choose one coherent convention: raw-dot maxima plus dimension-aware
`log2(e)/sqrt(head_dim)` in both paths, or already-scaled maxima with appropriately
changed alpha arithmetic. First retain legacy raw-dot convention for d16 and add
explicit d64/d128 constants/descriptor selection. Do not pre-scale on the CPU too.

## 4. Reuse probability across value slices

For d64/d128, the same finalized P tile contributes to four/eight 16-feature V
slices. Existing PE `mac`/`acc_ui` value controls do not update the resident register,
so reusing P across sequential VALUE commands is a plausible implementation. It
must be demonstrated by a trace and bit-accurate regression before relying on it.

For each KV tile, compute alpha and denominator once; for each output-feature
slice, apply `O_slice <- alpha * O_slice + P @ V_slice` exactly once. Keep alpha
stable until all value slices retire. Allocate separate accumulator addresses
for all slices and one shared denominator per query tile. Never re-run score or
sum-exp merely to obtain another output-feature slice.

At the end, compute reciprocal denominator once and normalize every output slice.
Legacy AttentionLseNorm also issues CMP RESET; split reset from normalization or
explicitly delay reset to the complete query-tile boundary. Prevent a following
tile from replacing alpha/reciprocal while earlier value/normalization writes are
still pending. Retain the proven AXI write-response/store-fence boundary before
reusing an output buffer. Extend compiler allocation and bounds checking rather
than silently aliasing existing accRAM allocations.

## 5. Concrete integration order and acceptance gates

| Step | Change | Gate before next step |
|---|---|---|
| 1 | Dedicated top-score tap/alignment in an isolated mesh harness | Tagged Q/K identity and non-symmetric data prove every (query,key) lane/time at sizes 4 and 16; actual profile latency, consecutive slices, no extra beats |
| 2 | Dot-only plan plus capture reservation | No CMP maximum/resident softmax/accRAM side effects; last score captured before command retires; reject issuance without credit; reset flushes outstanding work |
| 3 | Real EasyFloat bank additions | FP16 inputs/FP32 partials, d16/64/128 cancellation/overflow boundaries, randomized stalls, every result compared with matching arithmetic reference |
| 4 | Finalized-score replay, masks, scale/alpha | d16 legacy mode unchanged; d64/128 max/denominator/probability match reference; all-invalid row and causal diagonal/tails pass |
| 5 | Multi-slice PV and normalization | Separate output slices, online max increase across KV blocks, alpha once per slice, shared denominator once, full q/k/v mismatch detection |
| 6 | Software descriptor/compiler and full simulator | Head grouping/GQA, Qlen1/KVlen>1, unequal lengths, padded tails, repeated tasks; explicit unsupported rejection; no fallback |
| 7 | Integrated synthesis/P&R and board tests | Timing/resources assessed against A150 IFETCH baseline; new bit identity, no automatic programming; board numerical tests before model benchmark |

At step 1 use Q one-hot feature patterns and K entries encoding key/feature, then
non-symmetric random inputs so reversal/transposition cannot accidentally pass.
At steps 4/5 compare intermediate scores, maxima, denominators and numerators,
not only final logits. At step 6 prove packet/ISA compatibility and keep legacy
program behavior unchanged. Only after these gates should the real-model prefill
and decode paths be advertised as supported.

## Audit limitations

The initial audit was source-only. The later checkpoint below confirms raw mesh
query/key mapping and timing for direct controls. Full plan-relative U/j/c timing
through the production controller and scratchpad remains a deduction, not an
integrated RTL measurement. Capture/bank protocols are separately tested. Resource cost, achievable clock, model accuracy and throughput
remain unmeasured for this new datapath.


## Direct-drive mesh checkpoint

The optional pre-CMP probe and `GenerateMeshProbe` now test the real current-source
PE/CMP/mesh at 4x4 and 16x16 with peLatency=1. Direct input starts at Kbase; observed
raw score arrival is Kbase+2R+j+c and aligned arrival is Kbase+2R+C-1+j. Six distinct
Q/K tiles are tested in two groups separated by reset and explicit invalid-token
drain. Intra-group jobs also have idle gaps; no minimum-spacing overlap claim.
All expected/extra valid beats and FP32 payloads are checked. The precision vector
(1+2^-10)^2 retains 0x3f804008, distinct from FP16-rounded output.

This confirms the mapping for the tested direct-control schedule, not the complete
plan-relative U=Ls+2R equation through SRAM, InputDelayer and controller. Those
modules are absent from this harness. Probe-off 4x4 elaboration has no new port;
it is a structural smoke check, not a full legacy regression/equivalence proof.
