#!/usr/bin/env bash
set -euo pipefail
[ "$#" = 1 ] || { echo 'Usage: measure_normalize.sh <current-source NormalizeArithmetic.sv>'; exit 2; }
P=$(cd "$(dirname "$0")" && pwd)
OUT=$(mktemp -d /tmp/fsa-normalize-timing.XXXXXX)
echo "Results: $OUT"
cp -- "$1" "$OUT/NormalizeArithmetic.sv"
cp -- "$P/measure_normalize.tcl" "$OUT/measure.tcl"
python3 - "$OUT/wrapper.sv" <<'PY'
from pathlib import Path
import sys
ports=['.clock(clk)', '.reset(1\'b0)', '.io_denominator(den_r)', '.io_reciprocal_enable(enable_r)', '.io_reciprocal_valid(valid)', '.io_reciprocal(recip)']
for i in range(16):
 ports += [f'.io_numerator_{i}(num_r[{32*i}+:32])', f'.io_factors_{i}(factor_r[{32*i}+:32])', f'.io_result_{i}(product[{32*i}+:32])']
Path(sys.argv[1]).write_text('''module registered_normalize(input wire clk,input wire enable,
 input wire [31:0] denominator,input wire [511:0] numerator,factors,
 output reg valid_out,output reg [31:0] reciprocal_out,output reg [511:0] products_out);
 reg enable_r; reg [31:0] den_r;reg [511:0] num_r,factor_r;
 wire valid;wire [31:0] recip;wire [511:0] product;
 always @(posedge clk) begin
  enable_r<=enable;den_r<=denominator;num_r<=numerator;factor_r<=factors;
  valid_out<=valid;reciprocal_out<=recip;products_out<=product;
 end
 NormalizeArithmetic arithmetic(''' + ',\n'.join(ports) + ');\nendmodule\n')
PY
sha256sum "$OUT/NormalizeArithmetic.sv" "$OUT/wrapper.sv" "$OUT/measure.tcl" > "$OUT/inputs.sha256"
cd "$OUT"
"${FSA_VIVADO:-/opt/Xilinx_2020.2/Vivado/2020.2/bin/vivado}" -mode batch -source measure.tcl -tclargs "$OUT" > run.log 2>&1
sha256sum -c inputs.sha256 > verified.log
