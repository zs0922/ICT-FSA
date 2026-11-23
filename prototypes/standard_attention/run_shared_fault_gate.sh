#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-shared-fault-gate.XXXXXX")
printf 'Results: %s\n' "$OUT"
{ verilator --version; g++ --version; } > "$OUT/versions.txt" 2>&1
P="$ROOT/prototypes/standard_attention"
sha256sum "$P/attention_shared_read.sv" "$P/shared_autonomous_attention.sv" "$P/shared_fault_gate_core_stub.sv" "$P/test_shared_fault_gate.cpp" "$P/run_shared_fault_gate.sh" > "$OUT/source-sha256.txt"
verilator --assert --cc --exe --build -j 4 --top-module shared_autonomous_attention --Mdir "$OUT/model" "$P/attention_shared_read.sv" "$P/shared_autonomous_attention.sv" "$P/shared_fault_gate_core_stub.sv" "$P/test_shared_fault_gate.cpp" > "$OUT/build.log" 2>&1
"$OUT/model/Vshared_autonomous_attention" | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
