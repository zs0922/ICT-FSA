#!/usr/bin/env bash
set -euo pipefail
[ "$#" = 2 ] || { [ "$#" = 4 ] && [ "$3" = --case ]; } || { echo 'Usage: run_deepseek_captured_attention.sh <verified RTL package> <captured DeepSeek directory> [--case INDEX]'; exit 2; }
CASE=${4:-all}
[[ "$CASE" == all || "$CASE" =~ ^[0-9]+$ ]] || { echo 'Invalid case index'; exit 2; }
PACKAGE=$(realpath "$1")
export FSA_CAPTURE_ROOT=$(realpath "$2")
P=$(cd "$(dirname "$0")" && pwd)
OUT=$(mktemp -d /tmp/fsa-deepseek-captured-attention.XXXXXX)
printf 'Results: %s\n' "$OUT"
(cd "$PACKAGE" && sha256sum -c SHA256SUMS) > "$OUT/package-verification.log"
export FSA_CAPTURE_DESCRIPTORS="$OUT/descriptors.txt"
python3 "$P/prepare_model_capture.py" "$FSA_CAPTURE_ROOT" "$FSA_CAPTURE_DESCRIPTORS" > "$OUT/capture-validation.log"
sha256sum "$FSA_CAPTURE_DESCRIPTORS" "$PACKAGE/standard_attention_core.sv" "$PACKAGE/manifest.json" "$FSA_CAPTURE_ROOT/manifest.json" "$FSA_CAPTURE_ROOT"/case*/*.bin "$P/test_axi_control_attention.cpp" "$P/run_deepseek_captured_attention.sh" "$P/prepare_model_capture.py" "$P/../../examples/standard_attention/deepseek_snapshot.json" > "$OUT/source-sha256.txt"
# Validate the entire original capture first, then optionally select one original
# case through a recorded view. No fabricated model manifest or changed tensors.
python3 - "$FSA_CAPTURE_ROOT" "$OUT" "$CASE" <<'PYCASE'
from pathlib import Path
import json,sys
root,out=map(Path,sys.argv[1:3]);choice=sys.argv[3]
rows=(out/'descriptors.txt').read_text().splitlines(True)
selected=list(range(len(rows))) if choice=='all' else [int(choice)]
if any(i<0 or i>=len(rows) for i in selected):raise SystemExit('Case index out of range')
(out/'selection.json').write_text(json.dumps({'source':str(root),'source_case_indices':selected,
    'complete_capture_replay':choice=='all'},indent=2)+'\n')
if choice!='all':
    view=out/'selected-capture';view.mkdir()
    (view/'case00').symlink_to(root/f'case{selected[0]:02d}',target_is_directory=True)
    (out/'selected-descriptors.txt').write_text(rows[selected[0]])
PYCASE
if [ "$CASE" != all ]; then
 export FSA_CAPTURE_ROOT="$OUT/selected-capture"
 export FSA_CAPTURE_DESCRIPTORS="$OUT/selected-descriptors.txt"
fi
sha256sum "$OUT/selection.json" "$FSA_CAPTURE_DESCRIPTORS" >> "$OUT/source-sha256.txt"
verilator --assert --cc --exe --build -j 4 --top-module axi_control_attention \
 -CFLAGS '-fno-fast-math -ffp-contract=off -DFSA_CAPTURED_QKV' --Mdir "$OUT/model" \
 "$PACKAGE/standard_attention_core.sv" "$P/test_axi_control_attention.cpp" > "$OUT/build.log" 2>&1
(cd "$OUT" && "$OUT/model/Vaxi_control_attention") | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
if [ "$CASE" != all ]; then echo "SELECTED CASE ONLY: original index $CASE; not full-capture acceptance"; fi
