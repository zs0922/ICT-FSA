#!/usr/bin/env bash
set -euo pipefail
[ "$#" = 1 ] || { echo 'Usage: run_causal_prefix_attention.sh <verified package>'; exit 2; }
PACKAGE=$(realpath "$1")
P=$(cd "$(dirname "$0")" && pwd)
OUT=$(mktemp -d /tmp/fsa-causal-prefix-attention.XXXXXX)
echo "Results: $OUT"
(cd "$PACKAGE" && sha256sum -c SHA256SUMS) > "$OUT/package-verification.log"
sha256sum "$PACKAGE/manifest.json" "$PACKAGE/standard_attention_core.sv" "$P/test_causal_prefix_attention.cpp" "$P/test_axi_control_attention.cpp" "$0" > "$OUT/source-sha256.txt"
verilator --assert --cc --exe --build -j 4 --top-module axi_control_attention \
 -CFLAGS '-fno-fast-math -ffp-contract=off' --Mdir "$OUT/model" \
 "$PACKAGE/standard_attention_core.sv" "$P/test_causal_prefix_attention.cpp" > "$OUT/build.log" 2>&1
(cd "$OUT" && "$OUT/model/Vaxi_control_attention") | tee "$OUT/test.log"
# The reused driver exports first-tile metadata and final-task output. Do not
# pass those mismatched files to the single-tile Python reference checker.
printf '%s\n' 'MULTI_TILE: use the per-tile C++ oracle; exported first-tile metadata is not a final-task reference' > "$OUT/capture-scope.txt"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
