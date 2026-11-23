#!/usr/bin/env bash
set -euo pipefail
[ "$#" = 1 ] || { echo 'Usage: run_nm37_response_ownership.sh <elaboration>'; exit 2; }
ELAB=$(realpath "$1")
P=$(cd "$(dirname "$0")" && pwd)
OUT=$(mktemp -d /tmp/fsa-nm37-response-ownership.XXXXXX)
printf 'Results: %s\n' "$OUT"
sha256sum "$ELAB/standard/rtl/"*.sv "$P/test_nm37_response_ownership.cpp" "$P/run_nm37_response_ownership.sh" > "$OUT/source-sha256.txt"
verilator --assert --cc --exe --build -j 4 --top-module AXI4UserYanker --Mdir "$OUT/model" "$ELAB/standard/rtl/"*.sv "$P/test_nm37_response_ownership.cpp" > "$OUT/build.log" 2>&1
python3 - "$OUT" <<'PY'
import subprocess,sys,resource
from pathlib import Path
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
p=Path(sys.argv[1])
for mode,line in [('normal',None),('bad-r','UserYanker.scala:69'),('bad-b','UserYanker.scala:98')]:
 r=subprocess.run([str(p/'model/VAXI4UserYanker'),mode],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
 (p/(mode+'.log')).write_text(r.stdout)
 if line is None: assert r.returncode==0,r.stdout
 else: assert r.returncode<0 and line in r.stdout,(r.returncode,r.stdout)
 print('PASS:',mode,'exit',r.returncode,'expected assertion' if line else 'normal/recovery')
PY
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
