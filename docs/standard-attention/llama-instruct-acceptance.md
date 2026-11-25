# Llama-3.2-1B-Instruct acceptance

User-provided alternative to the originally planned Llama base model. It is not
the same checkpoint; earlier Qwen/DeepSeek acceptance does not cover this model.

- Repository: `meta-llama/Llama-3.2-1B-Instruct`.
- Snapshot: `9213176726f574b556790deb65791e0c5aa438b6`.
- Source on 151: `/home/zhangsi/ICT-FSA/model-snapshots/Llama-3.2-1B/models--meta-llama--Llama-3.2-1B-Instruct/snapshots/9213176726f574b556790deb65791e0c5aa438b6`.
- 16 layers, 32 query heads, 8 KV heads, head dimension 64, hidden size 2048.
- All immediate snapshot files SHA256 pinned in
  `examples/standard_attention/llama_instruct_snapshot.json`; weights stay on 151.
- Float32 CPU reference and explicit FP16 Q/K, FP32 V, subnormal flush backend
  policy; model retains RoPE, projections, MLP, normalization and KV cache.
- First gate uses raw completion, not a chat template. It is a dispatch and
  numerical test, not an instruction-following quality evaluation.

Status: reduced random-weight Llama dispatch fixture passed; actual pretrained
software validation is next. No pretrained FPGA or performance pass claimed.
The legacy context/prefix budget tools assume 28 layers and d128 and must not
be used to accept this d64, 16-layer model until generalized and tested.
Old runtime directories, bitstreams and results remain unchanged.
