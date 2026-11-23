# DeepSeek-R1-Distill-Qwen-1.5B pinned software path

This is a separate software-emulation target, not accepted FPGA/model support.
The public model is pinned to revision
`ad9f0ae0864d7fbcd1cd905e3c6c5b069cc8b562`. The repository's
`examples/standard_attention/deepseek_snapshot.json` records exact config,
generation-config, tokenizer and weight SHA256 values. The 3554214621-byte
weight is pinned to official LFS SHA256
`58858233513d76b8703e72eed6ce16807b523328188e13329257fb9594462945`.
Small files were checked against the pinned Git blob IDs before creating the lock.

Its pinned config uses Qwen2, 28 layers, hidden size 1536, 12 query heads and two
KV heads (d128, GQA ratio six). `use_sliding_window=false`; the separate
`sliding_window=4096` field does not authorize enabling windowed attention in the
backend. The native checkpoint dtype is bfloat16; this comparison explicitly
loads CPU float32, then applies the existing FP16 QK / FP32 V / flush-subnormal
adapter policy. This is not a bfloat16-native implementation or long-context RoPE
validation. No remotely supplied Python model code is executed.

With the pinned model Python environment (Transformers 4.51.3), download only the
locked files into a separate cache, preserving the returned snapshot directory:

```bash
export HF_HOME=/path/to/separate/model-cache
SNAPSHOT=$(python - <<'PY'
import json
from pathlib import Path
from huggingface_hub import snapshot_download
lock=json.loads(Path('examples/standard_attention/deepseek_snapshot.json').read_text())
print(snapshot_download(repo_id=lock['repo'], revision=lock['revision'],
                        allow_patterns=list(lock['files'])))
PY
)
python examples/standard_attention/run_pretrained_emulation.py \
  --model deepseek-qwen --snapshot "$SNAPSHOT" \
  --out /path/to/new-deepseek-software-attempt --new-tokens 4 --threads 4
```

The runner requires the exact locked file set/hash and model config before
loading. It measures native CPU, teacher-forced emulated attention, and free
emulated generation with explicit zero FPGA calls. Default `--model qwen3`
retains the prior Qwen target; the board runner remains restricted to Qwen3.
No latency here is a board speedup measurement. Short greedy tokens without a
chat template are a plumbing smoke, not reasoning/model-quality evaluation.

Nine focused snapshot/board-runner tests pass, including missing/corrupt tokenizer,
wrong revision, enabled sliding window, accounting and no-device checks. Actual
DeepSeek fixed-weight inference is pending the complete weight download/hash
check; it is not established by these tests. Qwen RTL replay and physical builds
continue independently.
