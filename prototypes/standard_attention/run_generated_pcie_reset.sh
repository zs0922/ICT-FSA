#!/usr/bin/env bash
set -euo pipefail
if [ "$#" != 1 ]; then echo 'Usage: run_generated_pcie_reset.sh <elaborated RTL directory>'; exit 2; fi
RTL=$(realpath "$1")
P=$(cd "$(dirname "$0")" && pwd)
OUT=$(mktemp -d /tmp/fsa-generated-pcie-reset.XXXXXX)
printf 'Results: %s\n' "$OUT"
sha256sum "$RTL/HBMPLLResetControl.sv" "$RTL/HBMAsyncLevelSynchronizer.sv" "$P/test_generated_pcie_reset.cpp" "$P/run_generated_pcie_reset.sh" > "$OUT/source-sha256.txt"
verilator --cc --exe --build -j 2 -Wno-fatal --top-module HBMPLLResetControl --Mdir "$OUT/model" "$RTL/HBMPLLResetControl.sv" "$RTL/HBMAsyncLevelSynchronizer.sv" "$P/test_generated_pcie_reset.cpp" > "$OUT/build.log" 2>&1
"$OUT/model/VHBMPLLResetControl" | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
