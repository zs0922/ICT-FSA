#!/usr/bin/env bash
set -euo pipefail
[ "$#" = 2 ] || { echo 'Usage: measure_normalize_control.sh <NormalizeArithmetic.sv> <normalize.sv>'; exit 2; }
SELF=$(realpath "$0")
P=$(dirname "$SELF")
OUT=$(mktemp -d /tmp/fsa-normalize-control-timing.XXXXXX)
echo "Results: $OUT"
cp -- "$1" "$OUT/NormalizeArithmetic.sv"
cp -- "$2" "$OUT/normalize.sv"
cp -- "$P/measure_normalize_control.tcl" "$OUT/measure.tcl"
python3 - "$OUT" <<'PY'
from pathlib import Path
import re,sys
out=Path(sys.argv[1]);text=(out/'normalize.sv').read_text()
header=text.split(');',1)[0]
(out/'normalize.sv').write_text('`define FSA_NORMALIZE_PRODUCT_PIPELINE\n'+text+'\n`undef FSA_NORMALIZE_PRODUCT_PIPELINE\n')
# This wrapper mirrors the fixed normalization interface, not arbitrary SV.
ports=[('input','','clk'),('input','','reset'),('input','','begin_valid'),
 ('output','','begin_ready'),('input','[7:0]','value_dim'),
 ('input','[511:0]','denominator'),('input','[15:0]','row_valid'),
 ('input','','in_valid'),('output','','in_ready'),('input','[511:0]','numerator'),
 ('input','[6:0]','in_index'),('output','','out_valid'),('input','','out_ready'),
 ('output','[511:0]','out_bits'),('output','[6:0]','out_index'),
 ('output','','done'),('output','','protocol_error'),('output','','busy')]
for _,_,name in ports:
 if not re.search(r'\b'+name+r'\b',header):raise ValueError('interface changed: '+name)
lines=['module registered_normalize_control('+','.join(d+' '+('wire' if d=='input' else 'reg')+' '+w+' '+n for d,w,n in ports)+');']
connect=[];updates=[]
for direction,width,name in ports:
 if name=='clk':connect.append('.clk(clk)');continue
 internal=name+('_r' if direction=='input' else '_w')
 lines.append(('reg' if direction=='input' else 'wire')+' '+width+' '+internal+';')
 connect.append('.'+name+'('+internal+')')
 updates.append((internal+'<='+name if direction=='input' else name+'<='+internal)+';')
lines+=['normalize dut('+','.join(connect)+');','always @(posedge clk) begin',*updates,'end','endmodule']
(out/'wrapper.sv').write_text('\n'.join(lines)+'\n')
PY
sha256sum "$OUT/NormalizeArithmetic.sv" "$OUT/normalize.sv" "$OUT/wrapper.sv" "$OUT/measure.tcl" "$SELF" > "$OUT/inputs.sha256"
cd "$OUT"
"${FSA_VIVADO:-/opt/Xilinx_2020.2/Vivado/2020.2/bin/vivado}" -mode batch -source measure.tcl -tclargs "$OUT" > run.log 2>&1
sha256sum -c inputs.sha256 > verified.log
