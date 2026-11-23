#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
OUT=$(mktemp -d /tmp/fsa-board-guard.XXXXXX)
echo "Evidence directory: $OUT"
SOURCES=(
 "$ROOT/prototypes/standard_attention/attention_board_guard.sv"
 "$ROOT/prototypes/standard_attention/attention_startup_guard.sv"
 "$ROOT/prototypes/standard_attention/board_guard_test_shell.sv"
 "$ROOT/prototypes/standard_attention/test_board_guard.cpp"
 "$ROOT/prototypes/standard_attention/run_board_guard.sh"
)
sha256sum "${SOURCES[@]}" > "$OUT/source-sha256.txt"
verilator --version > "$OUT/versions.txt"
g++ --version >> "$OUT/versions.txt"
verilator --lint-only -Wall --top-module board_guard_test_shell "${SOURCES[0]}" "${SOURCES[1]}" "${SOURCES[2]}" > "$OUT/lint.log" 2>&1
verilator --assert --cc --exe --build -j 2 --top-module board_guard_test_shell \
 --Mdir "$OUT/model" "${SOURCES[0]}" "${SOURCES[1]}" "${SOURCES[2]}" "${SOURCES[3]}" > "$OUT/build.log" 2>&1
(cd "$OUT" && "$OUT/model/Vboard_guard_test_shell") | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
