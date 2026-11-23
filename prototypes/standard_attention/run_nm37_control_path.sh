#!/usr/bin/env bash
set -euo pipefail
if [ "$#" != 1 ]; then echo 'Usage: run_nm37_control_path.sh <NM37 elaboration result>'; exit 2; fi
ELAB=$(realpath "$1")
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
P="$ROOT/prototypes/standard_attention"
OUT=$(mktemp -d /tmp/fsa-nm37-control-path.XXXXXX)
printf 'Results: %s\n' "$OUT"
RTL="$ELAB/standard/rtl"
python3 "$P/audit_nm37_elaboration.py" "$ELAB" > "$OUT/structural-review.log"
python3 "$P/generate_control_path_test.py" "$RTL" "$OUT/nm37_control_path.sv"
sha256sum "$RTL"/*.sv "$P/generate_control_path_test.py" "$P/test_nm37_control_path.cpp" "$P/run_nm37_control_path.sh" "$OUT/nm37_control_path.sv" > "$OUT/source-sha256.txt"
{ verilator --version; g++ --version; } > "$OUT/versions.txt"
verilator --assert --cc --exe --build -j 4 -Wno-fatal --top-module nm37_control_path \
 --Mdir "$OUT/model" "$OUT/nm37_control_path.sv" "$RTL"/*.sv \
 "$P/test_nm37_control_path.cpp" > "$OUT/build.log" 2>&1
"$OUT/model/Vnm37_control_path" | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
