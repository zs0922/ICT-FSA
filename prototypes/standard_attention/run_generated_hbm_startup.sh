#!/usr/bin/env bash
set -euo pipefail
if [ "$#" != 1 ]; then echo 'Usage: run_generated_hbm_startup.sh <NM37 elaboration result>'; exit 2; fi
ELAB=$(realpath "$1")
P=$(cd "$(dirname "$0")" && pwd)
OUT=$(mktemp -d /tmp/fsa-generated-hbm-startup.XXXXXX)
printf 'Results: %s\n' "$OUT"
RTL="$ELAB/standard/rtl"
sha256sum "$RTL/HBMStartupControl.sv" "$RTL/HBMAsyncLevelSynchronizer.sv" "$P/test_generated_hbm_startup.cpp" "$P/run_generated_hbm_startup.sh" > "$OUT/source-sha256.txt"
verilator --assert --cc --exe --build -j 4 --top-module HBMStartupControl --Mdir "$OUT/model" "$RTL/HBMStartupControl.sv" "$RTL/HBMAsyncLevelSynchronizer.sv" "$P/test_generated_hbm_startup.cpp" > "$OUT/build.log" 2>&1
"$OUT/model/VHBMStartupControl" | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
