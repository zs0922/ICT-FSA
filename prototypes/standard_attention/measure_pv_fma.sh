#!/usr/bin/env bash
set -euo pipefail
[ "$#" = 1 ] || { echo 'Usage: measure_pv_fma.sh <current-source standalone PVArithmetic.sv>'; exit 2; }
P=$(cd "$(dirname "$0")" && pwd)
OUT=$(mktemp -d /tmp/fsa-pv-fma-timing.XXXXXX)
echo "Results: $OUT"
cp -- "$1" "$OUT/PVArithmetic.sv"
cp -- "$P/measure_pv_fma.tcl" "$OUT/measure.tcl"
cat > "$OUT/wrapper.sv" <<'SV'
module registered_pv_fma(input wire clk,input wire [31:0] a,b,c,
 output reg [31:0] result,output reg underflow);
 reg [31:0] ar,br,cr;
 wire [31:0] value;
 wire uf;
 always @(posedge clk) begin
  ar<=a;br<=b;cr<=c;result<=value;underflow<=uf;
 end
 PVArithmetic fma(.clock(clk),.reset(1'b0),.io_a(ar),.io_b(br),.io_c(cr),.io_out(value),.underflow(uf));
endmodule
SV
sha256sum "$OUT/PVArithmetic.sv" "$OUT/wrapper.sv" "$OUT/measure.tcl" > "$OUT/inputs.sha256"
cd "$OUT"
"${FSA_VIVADO:-/opt/Xilinx_2020.2/Vivado/2020.2/bin/vivado}" -mode batch -source measure.tcl -tclargs "$OUT" > run.log 2>&1
sha256sum -c inputs.sha256 > verified.log
