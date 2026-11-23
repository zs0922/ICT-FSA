#!/usr/bin/env bash
set -euo pipefail
if [ "$#" != 1 ]; then echo 'Usage: run_generated_reset_wrangler.sh <elaborated RTL directory>'; exit 2; fi
RTL=$(realpath "$1")
P=$(cd "$(dirname "$0")" && pwd)
OUT=$(mktemp -d /tmp/fsa-generated-reset-wrangler.XXXXXX)
printf 'Results: %s\n' "$OUT"
FILES=()
for MODULE in ResetWrangler AsyncResetRegVec_w14_i0 AsyncResetReg ResetCatchAndSync_d3 AsyncResetSynchronizerShiftReg_w1_d3_i0 AsyncResetSynchronizerPrimitiveShiftReg_d3_i0; do
 FILES+=("$RTL/$MODULE.sv")
done
sha256sum "${FILES[@]}" "$P/test_generated_reset_wrangler.cpp" "$P/run_generated_reset_wrangler.sh" > "$OUT/source-sha256.txt"
verilator --cc --exe --build -j 2 -Wno-fatal --top-module ResetWrangler --Mdir "$OUT/model" "${FILES[@]}" "$P/test_generated_reset_wrangler.cpp" > "$OUT/build.log" 2>&1
"$OUT/model/VResetWrangler" | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
