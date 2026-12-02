#!/usr/bin/env bash
# Isolated sequential synthesis, never implementation or board programming.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
RTL_DIR=${1:?Usage: run_pv_ooc.sh /absolute/path/to/validated/generated/rtl}
VIVADO=${VIVADO:-/opt/Xilinx_2020.2/Vivado/2020.2/bin/vivado}
[ -f "$RTL_DIR/PVArithmetic.sv" ] || { echo 'Missing validated PVArithmetic.sv' >&2; exit 2; }
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-pv-ooc.XXXXXX")
mkdir "$OUT/inputs"
cp "$RTL_DIR/PVArithmetic.sv" "$OUT/inputs/"
cp "$ROOT/prototypes/standard_attention/pv_accumulate.sv" "$OUT/inputs/"
cp "$ROOT/prototypes/standard_attention/experiments/pv_accumulate_interleaved.sv" "$OUT/inputs/"
cp "$ROOT/prototypes/standard_attention/experiments/synth_pv_ooc.tcl" "$OUT/inputs/"
printf 'create_clock -name pv_clock -period 6.667 [get_ports clk]\n' > "$OUT/inputs/clock.xdc"
sha256sum "$OUT"/inputs/* > "$OUT/inputs.sha256"
printf 'Results: %s\n' "$OUT"
cd "$OUT"
"$VIVADO" -version > "$OUT/vivado-version.txt"
for VARIANT in baseline n4; do
 "$VIVADO" -mode batch -source "$OUT/inputs/synth_pv_ooc.tcl" \
  -tclargs "$OUT/inputs" "$VARIANT" "$OUT/$VARIANT" \
  -log "$OUT/$VARIANT.log" -journal "$OUT/$VARIANT.jou" > "$OUT/$VARIANT-console.log" 2>&1
done
sha256sum -c "$OUT/inputs.sha256" > "$OUT/input-verification.log"
python3 "$ROOT/prototypes/standard_attention/experiments/summarize_pv_ooc.py" "$OUT" > "$OUT/resource-summary-console.json"
printf 'Completed OOC synthesis only: %s\n' "$OUT"
