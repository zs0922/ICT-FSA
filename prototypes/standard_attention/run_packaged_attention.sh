#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
if [ "$#" != 1 ]; then echo 'Usage: bash run_packaged_attention.sh <verified package directory>' >&2; exit 2; fi
PACKAGE=$(realpath "$1")
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-packaged-attention.XXXXXX")
printf 'Results: %s\n' "$OUT"
(cd "$PACKAGE" && sha256sum -c SHA256SUMS) > "$OUT/package-verification.log"
P="$ROOT/prototypes/standard_attention"
sha256sum "$PACKAGE/manifest.json" "$PACKAGE/standard_attention_core.sv" "$P/test_axi_control_attention.cpp" "$P/run_packaged_attention.sh" > "$OUT/source-sha256.txt"
{ verilator --version; g++ --version; } > "$OUT/versions.txt" 2>&1
# No external preprocessor defines: the packaged delivery must be self-contained.
verilator --assert --cc --exe --build -j 4 --top-module axi_control_attention \
 -CFLAGS '-fno-fast-math -ffp-contract=off -DFSA_ONLINE_EXP_PIECES=64' \
 --Mdir "$OUT/model" "$PACKAGE/standard_attention_core.sv" \
 "$P/test_axi_control_attention.cpp" > "$OUT/build.log" 2>&1
(cd "$OUT" && "$OUT/model/Vaxi_control_attention") | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
