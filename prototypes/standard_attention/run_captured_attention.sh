#!/usr/bin/env bash
set -euo pipefail
[ "$#" = 2 ] || { echo 'Usage: run_captured_attention.sh <verified RTL package> <captured Qwen directory>'; exit 2; }
PACKAGE=$(realpath "$1")
export FSA_CAPTURE_ROOT=$(realpath "$2")
P=$(cd "$(dirname "$0")" && pwd)
OUT=$(mktemp -d /tmp/fsa-captured-attention.XXXXXX)
printf 'Results: %s\n' "$OUT"
(cd "$PACKAGE" && sha256sum -c SHA256SUMS) > "$OUT/package-verification.log"
export FSA_CAPTURE_DESCRIPTORS="$OUT/descriptors.txt"
python3 - "$FSA_CAPTURE_ROOT" "$FSA_CAPTURE_DESCRIPTORS" <<'PY'
from pathlib import Path
import json,hashlib,sys
p=Path(sys.argv[1]);m=json.loads((p/'manifest.json').read_text())
assert m['revision']=='c1899de289a04d12100db370d81485cdf75e47ca'
steps=m.get('steps',1);heads=16 if m.get('all_heads',False) else 1
assert 1<=steps<=12 and len(m['cases'])==28*heads*steps
rows=[]
for i,c in enumerate(m['cases']):
 assert c['layer']==(i//heads)%28 and c.get('step',0)==i//(28*heads) and c['head_dim']==128
 qb=c.get('query_base',0);qe=c['query_end'];kv=c['kv_length']
 assert qb==(0 if i//(28*heads)==0 else 4+i//(28*heads)) and qe==kv==5+i//(28*heads)
 if heads==16:assert c['query_head']==i%16 and c['kv_head']==(i%16)//2
 rows.append(f'{qb} {qe} {kv}\n')
 for k,h in c['hashes'].items():assert hashlib.sha256((p/f'case{i:02d}'/(k+'_input.bin')).read_bytes()).hexdigest()==h
Path(sys.argv[2]).write_text(''.join(rows))
PY
sha256sum "$FSA_CAPTURE_DESCRIPTORS" "$PACKAGE/standard_attention_core.sv" "$PACKAGE/manifest.json" "$FSA_CAPTURE_ROOT/manifest.json" "$FSA_CAPTURE_ROOT"/case*/*.bin "$P/test_axi_control_attention.cpp" "$P/run_captured_attention.sh" > "$OUT/source-sha256.txt"
verilator --assert --cc --exe --build -j 4 --top-module axi_control_attention \
 -CFLAGS '-fno-fast-math -ffp-contract=off -DFSA_CAPTURED_QKV' --Mdir "$OUT/model" \
 "$PACKAGE/standard_attention_core.sv" "$P/test_axi_control_attention.cpp" > "$OUT/build.log" 2>&1
(cd "$OUT" && "$OUT/model/Vaxi_control_attention") | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
