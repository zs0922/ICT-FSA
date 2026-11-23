# Real controller → online weight/state prototype

Run from the repository root:

```bash
bash prototypes/standard_attention/run_controller_online.sh
```

This integrated acceptance uses 64-piece EXP2 and an independent matching
arithmetic oracle. The standalone `run_online_softmax.sh` retains the 8/64-piece
accuracy comparison. The integrated runner emits a new
`/tmp/fsa-controller-online.*` directory with versions, constants, source hashes,
class origins and post-run source verification. Bootstrap/tool overrides match
the preceding controller runner. Verilator assertions are enabled.

## Interface sequence

`controller_online_softmax` preserves the full-row SRAM preload, prototype command,
capture credit and score probes of `controller_score_finalize`, adding `fresh`.
The public output now carries unnormalized online weights with `alpha_bits`,
`max_bits`, `max_valid` and `denominator_bits`.

1. Reset, then drain the unreset PE links with 96 invalid flush cycles.
2. Preload Q/K full rows while idle. This fixture does not implement production DMA.
3. Begin with head_dim=16/64/128 and absolute positions/causal descriptor.
   Use fresh=1 for a new query/head; use fresh=0 only for consecutive key tiles
   of the same query context.
4. Perform 1/4/8 stationary-load/dot slices, acquiring full-tile capture credit.
5. The wrapper automatically starts online processing once all score slices are
   finalized and the complete tile maximum is available.
6. Consume 16 indexed weight beats, each with 16 query lanes. busy stays asserted
   until the final beat is accepted; tile_done then pulses.
7. For continuation, preload the next K tile with the same Q, keep the descriptor
   fields unchanged and advance key_base by exactly 16. A missing prior context,
   changed query/head dimension/causal/KV-length or repeated/skipped key base faults.

Q contents and actual model/layer/head identity are not tagged or verified in
hardware. Reusing the same coordinates with a different Q/head requires fresh=1.
The interface permits fresh at a nonzero key base, which begins a new suffix-only
history; software is responsible for covering all intended keys. Ordinary idle
SRAM writes do not reset online state.

## Boundaries visible to tests

`raw_*` and `aligned_*` observe real PE score wavefronts. `score_*` observes the
finalized score handshake into the online stage; `tile_max_*` carries the
finalizer maximum, distinct from the public cumulative `max_*`.

Fresh and all descriptor fields are latched at outer begin. Starting online from
live caller inputs or from a partially computed maximum would be incorrect.
`score_ready` is an output observation, not externally driven flow control.
Any inner/context/online error blocks commands, writes, begin and public output
until reset+drain. Flush is a reset-drain mechanism, not a runtime pause/abort.

Outputs remain **unnormalized weights**. The denominator is ready for a future PV
stage, but no V data is consumed, no numerator or division is computed, and no
whole attention/model output is produced. Prototype simulation does not establish
150 MHz timing or resource use. PE pipeline and old bitstreams remain unchanged.

See [review, next PV contract and acceptance evidence](../../docs/standard-attention/controller-online-review.md).
