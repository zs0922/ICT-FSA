#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-attention-metrics.XXXXXX")
VERILATOR=${VERILATOR:-verilator}
printf 'Results: %s\n' "$OUT"
"$VERILATOR" --version > "$OUT/versions.txt"
"${CXX:-g++}" --version >> "$OUT/versions.txt"
sha256sum "$ROOT/prototypes/standard_attention/attention_metrics.sv" \
  "$ROOT/prototypes/standard_attention/test_attention_metrics.cpp" \
  "$ROOT/prototypes/standard_attention/run_attention_metrics.sh" > "$OUT/source-sha256.txt"
for WIDTH in 64 8; do
  "$VERILATOR" --assert --cc --exe --build -j 2 --top-module attention_metrics \
    -GCOUNTER_WIDTH="$WIDTH" -CFLAGS "-std=c++17 -DTEST_COUNTER_WIDTH=$WIDTH" \
    --Mdir "$OUT/model-$WIDTH" \
    "$ROOT/prototypes/standard_attention/attention_metrics.sv" \
    "$ROOT/prototypes/standard_attention/test_attention_metrics.cpp" > "$OUT/build-$WIDTH.log" 2>&1 || {
      cat "$OUT/build-$WIDTH.log" >&2
      exit 1
    }
  "$OUT/model-$WIDTH/Vattention_metrics" | tee "$OUT/test-$WIDTH.log"
done
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
printf 'COMPLETE: observer unit verification; no board or arithmetic execution claimed.\n'
