#!/usr/bin/env bash
set -euo pipefail
if [ "$#" != 1 ]; then echo 'Usage: run_nm37_startup_path.sh <NM37 elaboration result>'; exit 2; fi
ELAB=$(realpath "$1")
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
P="$ROOT/prototypes/standard_attention"
OUT=$(mktemp -d /tmp/fsa-nm37-startup-path.XXXXXX)
printf 'Results: %s\n' "$OUT"
RTL="$ELAB/standard/rtl"
python3 "$P/audit_nm37_elaboration.py" "$ELAB" > "$OUT/structural-review.log"
python3 "$P/generate_memory_path_test.py" "$RTL" "$P/axi_control_attention.sv" "$OUT/nm37_memory_attention.sv" --startup-path
sha256sum "$RTL"/*.sv "$P/axi_control_attention.sv" "$P/generate_memory_path_test.py" "$P/test_axi_control_attention.cpp" "$P/run_nm37_startup_path.sh" "$P/nm37_read_contention_fixture.sv" "$P/nm37_write_contention_fixture.sv" "$OUT/nm37_memory_attention.sv" > "$OUT/source-sha256.txt"
{ verilator --version; g++ --version; } > "$OUT/versions.txt"
verilator --assert --cc --exe --build -j 4 --top-module nm37_memory_attention \
 -CFLAGS '-fno-fast-math -ffp-contract=off -DFSA_NM37_MEMORY_PATH -DFSA_NM37_READ_CONTENTION -DFSA_NM37_WRITE_CONTENTION -DFSA_NM37_FULL_PATH -DFSA_NM37_STARTUP_PATH' \
 --Mdir "$OUT/model" "$OUT/nm37_memory_attention.sv" "$RTL"/*.sv "$P/nm37_read_contention_fixture.sv" "$P/nm37_write_contention_fixture.sv" \
 "$P/test_axi_control_attention.cpp" > "$OUT/build.log" 2>&1
(cd "$OUT" && "$OUT/model/Vnm37_memory_attention") | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
