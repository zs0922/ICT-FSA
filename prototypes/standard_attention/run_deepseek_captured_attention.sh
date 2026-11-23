#!/usr/bin/env bash
set -euo pipefail
[ "$#" = 2 ] || { echo 'Usage: run_deepseek_captured_attention.sh <verified RTL package> <captured DeepSeek directory>'; exit 2; }
PACKAGE=$(realpath "$1")
export FSA_CAPTURE_ROOT=$(realpath "$2")
P=$(cd "$(dirname "$0")" && pwd)
OUT=$(mktemp -d /tmp/fsa-deepseek-captured-attention.XXXXXX)
printf 'Results: %s\n' "$OUT"
(cd "$PACKAGE" && sha256sum -c SHA256SUMS) > "$OUT/package-verification.log"
export FSA_CAPTURE_DESCRIPTORS="$OUT/descriptors.txt"
python3 "$P/prepare_model_capture.py" "$FSA_CAPTURE_ROOT" "$FSA_CAPTURE_DESCRIPTORS" > "$OUT/capture-validation.log"
sha256sum "$FSA_CAPTURE_DESCRIPTORS" "$PACKAGE/standard_attention_core.sv" "$PACKAGE/manifest.json" "$FSA_CAPTURE_ROOT/manifest.json" "$FSA_CAPTURE_ROOT"/case*/*.bin "$P/test_axi_control_attention.cpp" "$P/run_deepseek_captured_attention.sh" "$P/prepare_model_capture.py" "$P/../../examples/standard_attention/deepseek_snapshot.json" > "$OUT/source-sha256.txt"
verilator --assert --cc --exe --build -j 4 --top-module axi_control_attention \
 -CFLAGS '-fno-fast-math -ffp-contract=off -DFSA_CAPTURED_QKV' --Mdir "$OUT/model" \
 "$PACKAGE/standard_attention_core.sv" "$P/test_axi_control_attention.cpp" > "$OUT/build.log" 2>&1
(cd "$OUT" && "$OUT/model/Vaxi_control_attention") | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
