# Online softmax statistics prototype

From the repository root:

```bash
# Candidate: 64-piece EXP2, default
bash prototypes/standard_attention/run_online_softmax.sh
# Same inputs/state logic, eight-piece accuracy baseline
FSA_ONLINE_EXP_PIECES=8 bash prototypes/standard_attention/run_online_softmax.sh
```

Each invocation creates a new `/tmp/fsa-online-softmax.*` output. The runner
compiles current EasyFloat sources and records tool versions, source hashes,
generated constants and post-run source verification. Bootstrap configuration
matches the controller prototype (`FSA_TOOL_JAR`, `FSA_MAVEN_CACHE`,
`CHISEL_FIRTOOL_PATH`, `FSA_CONST_PYTHON`). The strict uv shim runs the existing
`fp_consts.py` with an installed NumPy interpreter; it does not replace constants.

## Stream contract

The standalone `online_softmax` owns one 16-query history context. Each transaction:

1. Handshake begin with `fresh`, `tile_max_bits[16]`, `tile_max_valid[16]`.
2. Handshake exactly 16 indexed key beats: `in_bits[16]` and `in_keep[16]`.
3. Consume 16 output key beats: unnormalized exponential weights and keep bits.
   `alpha_bits`, `max_bits`, `denominator_bits`, `max_valid` accompany every beat.
4. On the last output handshake history commits; `tile_done` pulses. Only then
   can the next tile begin. `fresh=1` starts a new query context ignoring old state.

Input scores are already scaled by `1/sqrt(d)` and already have causal/padding
keep bits. This stage must not apply attention scaling or a second causal mask.
It recomputes kept maxima and checks them against the begin descriptor. Empty
lanes have invalid maxima and zero maximum payload. Signed zeros compare equal.

The stage buffers input and finishes all checks/arithmetic before publishing
output. On any error it closes input/output and keeps `protocol_error` until
reset. Missing beats require a caller watchdog. Reset discards history and pending
transaction validity. This prototype has no production frontend/context-ID queue.

## Arithmetic and downstream obligation

The stage computes the natural score difference, converts it once with FP32
`log2(e)` and evaluates the EasyFloat EXP2 approximation. The prototype defaults to 64 pieces;
`FSA_ONLINE_EXP_PIECES=8` reproduces the eight-piece accuracy baseline. The runner
passes the same validated piece count to both Scala generation and the C++ oracle,
and records it in `exp-pieces.txt` and generation/test logs. Production EXP2 tables
are unchanged.
Zero difference yields exactly 1. Base-two exponent <= -126 is explicitly zeroed.
Inputs must be normal finite FP32 or zero (including masked payloads); intermediate
NaN/Inf/unsupported results fault rather than represent successful work. Overflow
in subtraction/conversion therefore faults even if an ideal exponential would
have underflowed. This is a bounded-domain prototype, not full IEEE exp.

Denominator rounding order is: round `old_den*alpha`, then 16 ordered FP32
`den + weight` updates. The output weights are **not normalized probabilities**.
The later PV stage must rescale its old numerator with the same alpha, accumulate
these weights times V, and divide by the final denominator after all key tiles.
See [recurrence, numerical policy and review](../../docs/standard-attention/online-softmax-review.md).

This is a standalone component test. It does not yet connect to the preceding
controller/finalizer, perform PV or normalization, run a model, or establish
physical frequency/resource results. Arithmetic is combinational in this
prototype; no 150 MHz claim applies to it. Production PE and bitstreams are unchanged.
