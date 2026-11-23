#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-attention-shared-read.XXXXXX")
printf 'Results: %s\n' "$OUT"
{ verilator --version; g++ --version; } > "$OUT/versions.txt" 2>&1
sha256sum "$ROOT/prototypes/standard_attention/attention_shared_read.sv" "$ROOT/prototypes/standard_attention/test_attention_shared_read.cpp" "$ROOT/prototypes/standard_attention/run_attention_shared_read.sh" > "$OUT/source-sha256.txt"
verilator --assert --cc --exe --build -j 4 --top-module attention_shared_read --Mdir "$OUT/model" "$ROOT/prototypes/standard_attention/attention_shared_read.sv" "$ROOT/prototypes/standard_attention/test_attention_shared_read.cpp" > "$OUT/build.log" 2>&1
"$OUT/model/Vattention_shared_read" | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
