# Qwen2 dispatch audit (software framework scope)

The installed Transformers 4.51.3 `Qwen2Attention.forward` has been inspected:
projection and RoPE precede attention dispatch, full K/V are updated through the
model cache, and the custom dispatch receives `scaling` and `sliding_window`.
The adapter now admits `model_type=qwen2` alongside Llama and Qwen3. It retains
the existing strict causal-mask, standard-scale, CPU inference, GQA, explicit
FP16-QK/FP32-V/FTZ and poison-on-error contract. Any non-null sliding-window
argument is rejected before SA01 submission, even for a short input that would
happen to fit the window. Padding is also rejected before submission.

A two-layer, two-query-head/one-KV-head random Qwen2 model with d128 passes
five-token prefill plus one-token cached decode through software SA01 emulation.
Maximum absolute logits difference from native eager FP32: 2.54362822e-5 for
prefill and 1.91926956e-5 for decode, below the unchanged plumbing threshold 0.01.
There are four dispatches/eight completed emulated tiles and zero FPGA calls.
Llama d64 and Qwen3 d128 existing checks also pass. All 58 unit tests pass.
Framework startup prints its generic eager/sliding-window warning; the explicit
negative window test confirms this adapter rejects windowed execution rather
than silently using full causal attention.

Run with the pinned model Python environment:

```bash
python examples/standard_attention/check_transformers_adapter.py
python -m unittest discover -s examples/standard_attention -p 'test_*.py'
```

This removes one framework-family limitation for the planned Qwen-based DeepSeek
path. It does not establish support for actual pretrained DeepSeek weights,
tokenizer, generation policy, long-context RoPE, model quality or board execution.
Those need a separately pinned model snapshot and the same numerical/model/board
acceptance sequence as Qwen3. The existing pretrained board runner deliberately
remains restricted to its fully pinned Qwen3 snapshot.

Evidence and hashes: `evidence/qwen2-adapter`.
