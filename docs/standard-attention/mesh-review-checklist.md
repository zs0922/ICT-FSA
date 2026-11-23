# Mesh score-extraction review and acceptance vectors

This is an acceptance checklist, not a claim that every listed vector has run. It reviews `SystolicArray.scala`, `datapath.md`, the mask/capture prototypes and `REAL_ADDER.md`. The original real-adder test feeds synthetic FP32 contributions; the separate mesh checkpoint (`973040a5`) exercises Q/K loading, PE multiplication, vertical MAC traversal, pre-CMP extraction and column deskew. Consult each checkpoint evidence record for its actual coverage; neither test alone establishes full production attention.

## 1. Establish the extraction and index contract first

The current production array wires `cmp_in = pipe_no_reset(col.head.io.u_output)` into CMP and seeds each upward column from FP32 zero. Existing public `acc_out` comes from bottom PE downward outputs; it is **not automatically the unquantized upward QK score**. Capture the upward FP32 score before CMP conversion, retaining the existing link latency. Record, for each valid output, `(tile_id, dimension_slice, query_index, key_index, cycle, lane, bits)`. Explicitly establish whether lanes correspond to queries or keys instead of inferring this from array drawings.

The capture prototype expects 16 aligned beats of 16 lanes. The real mesh has horizontal column skew. A deskew unit or tagged bank writes are required unless measured output timing proves that the chosen tap is already aligned. InputDelayer/OutputDelayer names are not evidence of alignment at a new tap. Test raw pre-deskew and aligned output streams separately.

## 2. Concrete arithmetic and layout vectors

All listed nonzero Q/K values are exactly FP16-representable. Build the expected answer from quantized Q/K and the actual PE reduction order. The staged EasyFloat reference, not an unrestricted host FP32 dot product, is the bit-level authority.

| Vector | Input and expected numerical property | Bug exposed |
|---|---|---|
| Asymmetric rank-one | `Q[i,0]=i+1`, `K[j,0]=2*j+3`, other dimensions zero. Score `[i,j]=(i+1)*(2*j+3)`. In particular `[0,1]=5`, `[1,0]=6`. | Query/key transpose, reversed rows/columns, off-by-one loading |
| Single-pair impulse | Only `Q[i,t]=2` and `K[j,t]=3` are nonzero. Exactly score `[i,j]=6`. Sweep all 256 `(i,j)` pairs, with `t=(i+3*j)%16`; then independently sweep every dimension at several asymmetric pairs. | Lane mapping, resident-row loading, wrong dimension traversal, stale state |
| Distinct dimension signs | Alternate positive/negative power-of-two products; give every dimension a distinct contribution, with selected cancellation pairs. Keep finite normal results. | Skipped/duplicated dimensions and premature absolute-value/max operations |
| Pre-CMP precision discriminator | Within one slice, set `q0=k0=1`, `q1=2^-5`, `k1=2^-6`, all others zero. Exact FP32 score is `1+2^-11`, hex `0x3f801000`. FP16 RNE round-trip is `1`, hex `0x3f800000`. | Accidentally capturing CMP's FP16-converted bypass rather than FP32 score |
| Precision across slices | Slice 0 produces `1+2^-11` as above; slice 1 produces `-1` using `q0=-1,k0=1`; remaining slices zero. Correct retained partial score is `2^-11`; an intermediate FP16 round-trip loses it. | FP16 partial-score storage, wrong accumulation sequencing |
| Slice fingerprints | At d64 use four slice contributions `1,2,4,8` (expected 15); at d128 use `1,2,4,8,16,32,64,128` (expected 255). Then use signed cancellation and an independently generated bounded random tile. | Lost/duplicated slices; fingerprints alone do not prove order, so use rounding-sensitive/cancellation fixtures too |
| Tile reuse | Consecutive tiles A/B/A with different signs and indices, no global reset. First slice must overwrite every score bank. | Uninitialized banks and inter-tile contamination |

Avoid using Q=K, all-ones or symmetric score matrices as the only layout tests: transposes can pass. Avoid symmetric powers-of-two-only arithmetic as the sole numerical test: it does not exercise rounding. FP16×FP16 product plus FP32 FMA accumulation has a specific rounding order; adding independent 16-dimensional slice sums is not guaranteed bitwise identical to one 64-dimensional sequential accumulation. State which schedule the new architecture implements and mirror it in the reference.

## 3. Mask position and token association

Test the extracted score matrix together with a separately checked mask/tag stream, before claiming masked softmax integration:

- Causal diagonal tile at query/key base 0: query 0 admits only key 0; query 15 admits keys 0..15. This distinguishes a lower-triangular keep mask from its transpose.
- Off-diagonal tiles: queries 16..31 with keys 0..15 are fully visible; queries 0..15 with keys 16..31 are fully masked.
- Nonaligned boundary: query absolute position 17, key base 16, valid KV length 19; keys 16 and 17 visible, key 18 causal-masked and 19+ padding-masked.
- Decode: a single valid query at absolute position 32 with KV length 33 must see keys 0..32. Do not treat its local row index 0 as absolute position 0.
- Invalid query rows return no effective keys regardless of payload; valid KV length zero yields an empty row. All-masked softmax must return zero without inf-minus-inf NaNs when integrated.
- Advance the live descriptor to tile B while tile A still drains. Masks and indices for A must retain A's positions/lengths; live descriptor wires must not retag in-flight scores.
- Use an asymmetric high-score forbidden key to prove masking happens before row-max/exp/sum, not only by zeroing final PV output.

## 4. Timing, validity and reset acceptance

1. Reserve an entire wavefront before the first issued score. Send continuous mesh outputs while every adder is stalled; count exactly 256 captures per slice and 256 outputs per finalized tile, with unique tags.
2. Vary control-valid gaps independently of operand values. Inject nonzero poison payloads on invalid tokens; neither bank content nor output count may change.
3. Reset during resident Q load, upward MAC flight, partial capture, pending real-adder response and stalled output. Reset must flush **upstream mesh links, aligner, capture and adder valid state together**, or suppress/drain stale upstream tokens before accepting a new transaction.
4. The existing production helper uses `withReset(false.B){ Pipe(in) }`; therefore resetting only the new capture block does not establish that the old mesh's in-flight tokens disappeared. Add explicit epoch/valid flush or a documented bounded drain protocol and test it.
5. After each aborted operation, issue a fully different tile and check all words. A stale response must not be accepted as the new tile's first response.
6. Exercise output stalls on first/last beats, reservation refusal, unsolicited output diagnostics, and a malformed extra beat. Failure must be explicit; do not silently discard a valid mesh score.

## Acceptance evidence and current limits

Save generated-source hashes, tool versions, tap definition, complete tag mapping, vector seed, expected/actual bit patterns and mismatch cycle/lane. Require both numeric agreement and exact token counts; one cannot substitute for the other. Existing real-adder coverage excludes subnormal/NaN/Inf/overflow cases; do not enlarge its claim to all IEEE values. Add PyEasyFloat-special-value tests separately before a supported numerical-domain claim.

A passing mesh/capture test still does not validate online softmax, probability reuse across V output slices, production compiler scheduling, d64/d128 full attention, board timing or real-model inference. Those remain separate acceptance stages.
