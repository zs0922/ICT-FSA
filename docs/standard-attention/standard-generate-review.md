# EOS-aware standard generation client

Fixed-token measurements remain immutable. A separate client now calls actual
Transformers4.51.3 `model.generate()` with explicit greedy decoding, one beam,
model-owned cache, pinned EOS IDs and an output upper bound. The caller passes
an all-visible input attention mask so an EOS/pad-valued token within valid
chat role markers is not treated as input padding. No beam/sampling/padded
batch/serving support is claimed.

`standard_generate.py` validates CPU int64 batch1 input and EOS IDs, retains
raw per-step logits, verifies selected greedy tokens, and checks termination
is either the first newly generated EOS or the maximum new-token bound.
Input-prefix preservation and finite logits are required. The model remains
responsible for projections, RoPE, MLP, output head and KV cache.

`run_pretrained_generate.py` is an explicit `--mode software` or `--mode fpga`
entry. It pins existing model locks, framework and numeric policy, runs native
CPU then the selected attention backend, and records actual generated count
and layer dispatches. Software mode opens no XDMA device. FPGA mode requires
operator-confirmed image SHA, explicit device/BDF/MMIO and exclusive ownership;
it never programs/resets/retries/falls back. Divergence raises and preserves
evidence. Possible device access is recorded before transport open.

Five targeted tests pass: EOS-first and max-bound GenerationMixin fixtures,
invalid input rejection, existing random Llama d64 cache dispatch and adapter
rejection/lifecycle checks. [Evidence](evidence/standard-generate-unit01/review.json).
This does not yet prove real-weight software or physical FPGA generate()
acceptance. The old fixed16-token chat emitted EOT at token8; this client
should independently establish the stop rather than truncating saved outputs.

## Reproduce software check

Use a separate checkout/runtime containing these new sources; the previous
frozen model runtime and tools do not contain this client. Set `GEN_SOURCE` to
that checkout, use the existing locked Torch/Transformers environment and model
snapshot from [Llama reproduction](llama-instruct-reproduction.md).

```bash
"$PY" -u "$GEN_SOURCE/examples/standard_attention/run_pretrained_generate.py" \
  --mode software --model llama-instruct --snapshot "$SNAP" \
  --chat-template --max-new-tokens 16 --threads 4 \
  --out "$GEN_SOURCE/software-generate-chat-FRESH-NAME"
```

Preserve provenance, calls, summary and raw logits. Compare complete generated
IDs, stop reason/EOS, actual dispatch count and finite saved logits. Counts
are16 layers times actual generated tokens, not the configured upper bound.

For actual FPGA, use another fresh output:

```bash
"$PY" -u "$GEN_SOURCE/examples/standard_attention/run_pretrained_generate.py" \
  --mode fpga --model llama-instruct --snapshot "$SNAP" \
  --chat-template --max-new-tokens 16 --threads 4 \
  --out "$GEN_SOURCE/fpga-generate-chat-FRESH-NAME" \
  --bitstream "$BIT" \
  --confirm-loaded-bit-sha256 91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43 \
  --exclusive-device-and-workspace --device xdma0 --bdf 0000:18:00.0 \
  --mmio-module "$GEN_SOURCE/generators/fsa/python/fsa/xdma_mmio.py"
```

Wait for the current matrix's actual process to exit and check device mapping/
idle ownership before any FPGA launch. One-shot wall timing includes helper
configuration and retained-logit validation, excludes model load/tokenization,
and is not comparable to the fixed-token repeated request timer. No hardware
cycles/bubble, TTFT/ITL or repeated performance claim is made by this client.
