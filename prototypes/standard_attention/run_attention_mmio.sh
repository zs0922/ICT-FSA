#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-attention-mmio.XXXXXX")
printf 'Results: %s\n' "$OUT"
{ verilator --version; g++ --version; } > "$OUT/versions.txt" 2>&1
P="$ROOT/prototypes/standard_attention"
sha256sum "$P/attention_mmio.sv" "$P/test_attention_mmio.cpp" "$P/run_attention_mmio.sh" > "$OUT/source-sha256.txt"
verilator --assert --cc --exe --build -j 4 --top-module attention_mmio --Mdir "$OUT/model" "$P/attention_mmio.sv" "$P/test_attention_mmio.cpp" > "$OUT/build.log" 2>&1
(cd "$OUT" && "$OUT/model/Vattention_mmio") | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
