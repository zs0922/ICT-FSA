#!/usr/bin/env bash
# Isolated outputs; never rebuild or overwrite the production FPGA image.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PYTHON_BIN=${FSA_TEST_PYTHON:-python3}
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-standard-tests.XXXXXX")
printf 'Results: %s\n' "$OUT"
"$PYTHON_BIN" "$ROOT/examples/standard_attention/test_reference.py" > "$OUT/reference.log" 2>&1
"$PYTHON_BIN" "$ROOT/examples/standard_attention/test_tiled.py" > "$OUT/tiled.log" 2>&1
for NAME in position_mask score_tile; do
  if [ "$NAME" = position_mask ]; then TEST=test_mask.cpp; else TEST=test_score.cpp; fi
  verilator --cc --exe --build --top-module "$NAME" --Mdir "$OUT/$NAME" \
    "$ROOT/prototypes/standard_attention/$NAME.sv" \
    "$ROOT/prototypes/standard_attention/$TEST" > "$OUT/$NAME-build.log" 2>&1
  "$OUT/$NAME/V$NAME" | tee "$OUT/$NAME-test.log"
done
printf 'PASS: CPU semantic tests and standalone RTL protocols; no FPGA execution\n'
