#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-control-bridge.XXXXXX")
printf 'Results: %s\n' "$OUT"
P="$ROOT/prototypes/standard_attention"
{ verilator --version; g++ --version; } > "$OUT/versions.txt" 2>&1
sha256sum "$P/attention_control_bridge.sv" "$P/test_attention_control_bridge.cpp" "$P/run_attention_control_bridge.sh" > "$OUT/source-sha256.txt"
verilator --assert --cc --exe --build -j 4 --top-module attention_control_bridge --Mdir "$OUT/model" "$P/attention_control_bridge.sv" "$P/test_attention_control_bridge.cpp" > "$OUT/build.log" 2>&1
"$OUT/model/Vattention_control_bridge" | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
