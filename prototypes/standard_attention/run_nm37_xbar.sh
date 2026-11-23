#!/usr/bin/env bash
set -euo pipefail
if [ "$#" != 1 ]; then echo 'Usage: run_nm37_xbar.sh <NM37 elaboration result>'; exit 2; fi
ELAB=$(realpath "$1")
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
P="$ROOT/prototypes/standard_attention"
OUT=$(mktemp -d /tmp/fsa-nm37-xbar.XXXXXX)
printf 'Results: %s\n' "$OUT"
RTL="$ELAB/standard/rtl"
python3 "$P/audit_nm37_elaboration.py" "$ELAB" > "$OUT/structural-review.log"
sha256sum "$RTL"/*.sv "$P/test_nm37_xbar.cpp" "$P/run_nm37_xbar.sh" > "$OUT/source-sha256.txt"
{ verilator --version; g++ --version; } > "$OUT/versions.txt"
verilator --assert --cc --exe --build -j 4 --top-module AXI4Xbar \
 --Mdir "$OUT/model" "$RTL"/*.sv "$P/test_nm37_xbar.cpp" > "$OUT/build.log" 2>&1
"$OUT/model/VAXI4Xbar" | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
