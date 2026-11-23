#!/usr/bin/env bash
set -euo pipefail
if [ "$#" != 1 ]; then echo 'Usage: run_nm37_implementation.sh <accepted elaboration directory>'; exit 2; fi
ELAB=$(realpath "$1")
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
P="$ROOT/prototypes/standard_attention"
VIVADO=${FSA_VIVADO:-/opt/Xilinx_2020.2/Vivado/2020.2/bin/vivado}
OUT=$(mktemp -d /tmp/fsa-nm37-standard-implementation.XXXXXX)
printf 'Results: %s\n' "$OUT"
python3 "$P/audit_nm37_elaboration.py" "$ELAB" > "$OUT/structural-review.log"
# Verify the elaboration's original provenance before copying it.
sha256sum -c "$ELAB/source-sha256.txt" > "$OUT/elaboration-source-verification.log"
cp -a "$ELAB/standard" "$OUT/design"
mkdir "$OUT/shell"
cp -a "$ROOT/fpga/fpga-shells/xilinx" "$OUT/shell/"
cp "$P/implement_nm37_standard.tcl" "$OUT/implement.tcl"
cp "$P/annotate_reset_chain.tcl" "$OUT/annotate_reset_chain.tcl"
python3 - "$OUT" <<'PY'
from pathlib import Path
import sys,json,hashlib
out=Path(sys.argv[1]);rtl=out/'design/rtl'
names=[]
for f in ('filelist.f','firrtl_black_box_resource_files.f'):
 for line in (rtl/f).read_text().splitlines():
  if not line.strip():continue
  name=line.strip().removeprefix('./')
  p=rtl/name
  if not p.is_file() or p.resolve().parent!=rtl.resolve():raise SystemExit('Nonlocal/missing RTL: '+str(p))
  if str(p) not in names:names.append(str(p))
(out/'design/sources.f').write_text('\n'.join(names)+'\n')
files=[p for p in out.rglob('*') if p.is_file()]
(out/'inputs.json').write_text(json.dumps({str(p.relative_to(out)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)},indent=2)+'\n')
PY
"$VIVADO" -version > "$OUT/version.log" 2>&1
export FSA_STANDARD_IMPL="$OUT"
mapfile -t IPS < <(find "$OUT/design" -maxdepth 1 -name '*.vivado.tcl' | sort)
cd "$OUT/design"
set +e
"$VIVADO" -mode batch -source "$OUT/implement.tcl" -tclargs \
 -top-module NM37FPGATestHarness -F "$OUT/design/sources.f" -board nm37 \
 -ip-vivado-tcls "${IPS[*]}" > "$OUT/implementation.log" 2>&1
rc=$?
set -e
printf '%s\n' "$rc" > "$OUT/exit-code.txt"
python3 - "$OUT" <<'PY'
from pathlib import Path
import sys,json,hashlib
out=Path(sys.argv[1])
for name,h in json.loads((out/'inputs.json').read_text()).items():
 assert hashlib.sha256((out/name).read_bytes()).hexdigest()==h,name
print('PASS: frozen implementation inputs unchanged')
PY
exit "$rc"
