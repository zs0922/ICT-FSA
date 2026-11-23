# Connected controller-to-attention prototype

This is a simulation integration of the real matrix controller, scratchpad,
16x16 PE mesh, FP32 dimension-slice accumulation, scale/mask, online softmax,
FP32 PV numerator and final normalization. It is not the production accelerator
frontend, a board design, or a real-model backend yet.

## Reproduction

```bash
bash prototypes/standard_attention/run_controller_attention.sh
```

Use the same compiler/cache environment as `run_controller_online.sh`. The runner
uses a fresh `/tmp/fsa-controller-attention.*` directory, current-source Scala
classes, a unified Chisel elaboration, Verilator assertions and final source hash
verification. It supports only 64 EXP2 pieces and the improved 0.75 reciprocal
seed. The standalone runners remain available for arithmetic A/B characterization.

Override `FSA_TOOL_JAR`, `FSA_MAVEN_CACHE`, `CHISEL_FIRTOOL_PATH` and
`FSA_CONST_PYTHON` for your machine. The bootstrap JAR supplies dependencies, not
the tested arithmetic/controller classes. Existing generated RTL and bitstreams
are not reused as evidence for this prototype.

## Host/testbench sequence

1. Reset and run 96 invalid flush cycles as required by the unreset mesh links.
2. Preload current Q/K dimension slices through the scratchpad write port while
   idle. Layout and controller command sequencing match `CONTROLLER_ONLINE.md`.
3. Handshake begin with head_dim, value_dim, query range, causal flag, KV length,
   key_base, fresh and last_tile. All transaction fields are latched.
4. Issue load/reserve/dot commands for each 16-feature QK slice (1/4/8 slices).
   The actual controller generates scratchpad reads and PE wavefronts.
5. Supply V on value_valid/value_ready: each beat is one output feature across
   16 keys, FP32, with sequential value_index. This is an external prototype
   input port, not a new production DMA or V scratchpad controller.
6. For nonfinal key tiles wait for tile_done, preload the next Q/K block and
   continue. For the final tile, consume feature-major output vectors (16 query
   lanes each), and wait for tile_done before treating the whole tensor as valid.

QK and V dimensions independently support 16/64/128. Each transaction handles
one block of up to 16 queries. Larger query sequences still require an external
loop with fresh context per query block/head. Head identity and Q content equality
are caller responsibilities; hardware validates descriptor continuity, not tensor
identity. GQA head selection and persistent KV-cache memory management are not
implemented by this prototype wrapper.

## Full-KV and lifecycle contract

Fresh tasks must begin at key_base=0. Continuations require exactly the next
16-key block and unchanged query range, head dimension, causal mode, KV length
and value dimension. `last_tile` must match `key_base + 16 >= kv_length` using
33-bit arithmetic. Out-of-range keys are rejected; empty KV uses one fully masked
key_base=0 tile with last_tile=true. A completed context cannot be continued:
start fresh for a new task. Padding and causal masking happen before softmax.

The top remains busy from accepted begin through PV retirement, and through the
last normalized output handshake on a final tile. It prevents a new begin or
scratchpad writes during this period. Internal online history commits earlier
than PV history; no subsequent tile may observe the intermediate state. Any
child error becomes a sticky whole-wrapper fault, blocking new commands, writes,
V transfers and output validity until reset. Fresh alone does not clear faults.
Runtime flush without reset is not a supported pause/recovery mechanism.

`tile_done` pulses for every successful key tile; it is **not** necessarily a
complete attention result. Only final tiles produce external attention outputs.
Normalization streams outputs, so a late error can follow partial output. The
consumer must discard the entire task on error and acknowledge success only on
final tile_done. Reset invalidates every child history together, followed by the
required mesh flush.

## Numerical and physical limits

The existing PE pipeline is unchanged. Q/K are FP16; per-slice dot and cross-slice
accumulation are FP32. Natural scores are scaled once by 1/sqrt(head_dim), then
masked. Online EXP2 uses 64-piece approximation; weights and V accumulation remain
FP32. Final output uses approximate reciprocal multiplication, with explicit
finite/normal-or-zero and underflow restrictions described in `PV_NORMALIZE.md`.

Tests compare intermediate scores, PWL weights and PV recurrence against independent
arithmetic oracles, and final outputs against true-exp attention computed from the
same FP32 scores. That comparison does not replace a full FP32 PyTorch QK matmul
accuracy study, model validation or a proof over all inputs. Simulation cycles
include testbench stalls and do not establish FPGA latency, frequency or speedup.
No layout/routing, resource utilization, new bitstream or board result is claimed.
