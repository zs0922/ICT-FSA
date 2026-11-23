#!/usr/bin/env bash
# Isolated outputs; never rebuild or overwrite the production FPGA image.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PYTHON_BIN=${FSA_TEST_PYTHON:-python3}
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-standard-tests.XXXXXX")
printf 'Results: %s\n' "$OUT"
"$PYTHON_BIN" "$ROOT/examples/standard_attention/test_reference.py" > "$OUT/reference.log" 2>&1
"$PYTHON_BIN" "$ROOT/examples/standard_attention/test_tiled.py" > "$OUT/tiled.log" 2>&1
"$PYTHON_BIN" "$ROOT/examples/standard_attention/test_model_shapes.py" > "$OUT/model-shapes.log" 2>&1
"$PYTHON_BIN" "$ROOT/examples/standard_attention/test_kv_cache.py" > "$OUT/kv-cache.log" 2>&1
for NAME in position_mask score_lane_mask score_tile score_capture; do
  SOURCES=("$ROOT/prototypes/standard_attention/$NAME.sv")
  case "$NAME" in
    position_mask) TEST=test_mask.cpp ;;
    score_lane_mask) TEST=test_lane_mask.cpp ;;
    score_tile) TEST=test_score.cpp ;;
    score_capture) TEST=test_capture.cpp; SOURCES+=("$ROOT/prototypes/standard_attention/score_tile.sv") ;;
  esac
  verilator --cc --exe --build --top-module "$NAME" --Mdir "$OUT/$NAME" \
    "${SOURCES[@]}" \
    "$ROOT/prototypes/standard_attention/$TEST" > "$OUT/$NAME-build.log" 2>&1
  "$OUT/$NAME/V$NAME" | tee "$OUT/$NAME-test.log"
done
printf 'PASS: CPU semantic tests and standalone RTL protocols; no FPGA execution\n'
