#!/usr/bin/env bash
set -euo pipefail
[ "$#" = 2 ] || { echo 'Usage: run_captured_attention.sh <verified RTL package> <captured Qwen directory>'; exit 2; }
PACKAGE=$(realpath "$1")
export FSA_CAPTURE_ROOT=$(realpath "$2")
P=$(cd "$(dirname "$0")" && pwd)
OUT=$(mktemp -d /tmp/fsa-captured-attention.XXXXXX)
printf 'Results: %s\n' "$OUT"
(cd "$PACKAGE" && sha256sum -c SHA256SUMS) > "$OUT/package-verification.log"
python3 - "$FSA_CAPTURE_ROOT" <<'PY'
from pathlib import Path
import json,hashlib,sys
p=Path(sys.argv[1]);m=json.loads((p/'manifest.json').read_text())
assert m['revision']=='c1899de289a04d12100db370d81485cdf75e47ca' and len(m['cases'])==28
for i,c in enumerate(m['cases']):
 assert c['layer']==i and c['head_dim']==128 and c['query_end']==5 and c['kv_length']==5
 for k,h in c['hashes'].items():assert hashlib.sha256((p/f'case{i:02d}'/(k+'_input.bin')).read_bytes()).hexdigest()==h
PY
sha256sum "$PACKAGE/standard_attention_core.sv" "$PACKAGE/manifest.json" "$FSA_CAPTURE_ROOT/manifest.json" "$FSA_CAPTURE_ROOT"/case*/*.bin "$P/test_axi_control_attention.cpp" "$P/run_captured_attention.sh" > "$OUT/source-sha256.txt"
verilator --assert --cc --exe --build -j 4 --top-module axi_control_attention \
 -CFLAGS '-fno-fast-math -ffp-contract=off -DFSA_CAPTURED_QKV' --Mdir "$OUT/model" \
 "$PACKAGE/standard_attention_core.sv" "$P/test_axi_control_attention.cpp" > "$OUT/build.log" 2>&1
(cd "$OUT" && "$OUT/model/Vaxi_control_attention") | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
