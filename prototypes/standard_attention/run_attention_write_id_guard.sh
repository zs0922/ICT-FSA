#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-write-id-guard.XXXXXX")
printf 'Results: %s\n' "$OUT"
P="$ROOT/prototypes/standard_attention"
{ verilator --version; g++ --version; } > "$OUT/versions.txt" 2>&1
sha256sum "$P/attention_write_id_guard.sv" "$P/test_attention_write_id_guard.cpp" "$P/run_attention_write_id_guard.sh" > "$OUT/source-sha256.txt"
verilator --assert --cc --exe --build -j 4 --top-module attention_write_id_guard --Mdir "$OUT/model" "$P/attention_write_id_guard.sv" "$P/test_attention_write_id_guard.cpp" > "$OUT/build.log" 2>&1
"$OUT/model/Vattention_write_id_guard" | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
