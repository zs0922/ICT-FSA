#!/usr/bin/env bash
# Independent candidate workflow. Never reprograms a board or overwrites attempts.
set -eEuo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=${IFETCH_OUT:?Set IFETCH_OUT to a fresh absolute experiment output directory}
[[ "$OUT" = /* && "$OUT" != *' '* ]] || { echo 'Absolute output path without spaces required'; exit 2; }
export RISCV=${RISCV:?Set RISCV to the installed simulator libraries/toolchain}
export USE_CHISEL6=1
export SBT_OPTS=${SBT_OPTS:-"-Dsbt.ivy.home=$HOME/.ivy2 -Dsbt.global.base=$HOME/.sbt -Dsbt.boot.directory=$HOME/.sbt/boot -Dsbt.supershell=false -Dsbt.server.autostart=false"}
export CHISEL_FIRTOOL_PATH=${CHISEL_FIRTOOL_PATH:-$(dirname "$(command -v firtool)")}
export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:-} -Dfsa.pePipeline=true -Dfsa.pipelineConservative=false -Dfsa.fanoutSplit=false -Dfsa.nm37MHz=150 -Dfsa.instructionFetch=true"
phase=${1:-help}
trap 'echo "FAILED: $phase. Preserve $OUT and logs; do not manufacture success markers." >&2' ERR
jar="$OUT/generator.jar"
case "$phase" in
 build)
  [[ ! -e "$OUT" ]] || { echo 'Output already exists; choose a new build attempt'; exit 2; }
  mkdir -p "$OUT/logs"
  git -C "$ROOT" rev-parse HEAD > "$OUT/source-commit.txt"
  git -C "$ROOT" status --short > "$OUT/source-status.txt"
  make -C "$ROOT/fpga" SUB_PROJECT=nm37 CONFIG=EmptyNM37Config GENERATOR_CLASSPATH="$jar" "$jar" > "$OUT/logs/assembly.log" 2>&1
  python3 "$ROOT/scripts/inst-fetch/check_jar.py" --jar "$jar" --report "$OUT/generator.check.json"
  sha256sum "$jar" > "$OUT/generator.sha256"
  ;;
 tracker)
  python3 "$ROOT/scripts/inst-fetch/verify_tracker.py" --out "$OUT/tracker"
  ;;
 store)
  python3 "$ROOT/scripts/inst-fetch/verify_store.py" --jar "$jar" \
    --scalac "${SCALAC_JAR:?Set scala compiler jar}" \
    --plugin "${CHISEL_PLUGIN_JAR:?Set chisel plugin jar}" --out "$OUT/store"
  ;;
 unit)
  python3 "$ROOT/scripts/inst-fetch/verify.py" --jar "$jar" \
    --scalac "${SCALAC_JAR:?Set scala-compiler 2.13.16 jar path}" \
    --plugin "${CHISEL_PLUGIN_JAR:?Set chisel-plugin 2.13.16 / 6.7.0 jar path}" --out "$OUT/unit"
  ;;
 sim)
  n=${2:-4}; case "$n" in 4|16) ;; *) echo 'Use array size 4 or 16'; exit 2;; esac
  cfg="FSA${n}X${n}Fp16Config"; sim="$OUT/sim$n"; name="chipyard.harness.TestHarness.$cfg"
  [[ -f "$jar" && ! -e "$sim" ]] || { echo 'Require generator.jar and unused sim output'; exit 2; }
  mkdir "$sim"
  make -C "$ROOT/sims/verilator" -j"${IFETCH_JOBS:-8}" CONFIG="$cfg" \
    CC="${CC:-/usr/bin/gcc}" CXX="${CXX:-/usr/bin/g++}" LINK="${CXX:-/usr/bin/g++}" \
    GENERATOR_CLASSPATH="$jar" -o "$jar" build_dir="$sim/generated-src/$name" sim="$sim/simulator" default > "$sim/build.log" 2>&1
  for mode in 0 1; do
    for seq in "$n" "$((n*2))" "$((n*4))"; do
      result="$sim/mode$mode-seq$seq"; mkdir "$result"
      FSA_SIM_TASKS=3 FSA_SIM_FETCH="$mode" FSA_SIM_FETCH_PRELOAD=1 PYTHONPATH="$ROOT/generators/easyfloat" \
        "${FSA_PYTHON:?Set project Python interpreter}" "$ROOT/scripts/inst-fetch/verify_system.py" \
        --binary "$sim/simulator" --config "$sim/generated-src/$name/$name.FSAConfig.json" \
        --seq "$seq" --serialize-output-store --out "$result" > "$result/test.log" 2>&1
    done
  done
  ;;
 elaborate)
  name=chipyard.fpga.nm37.NM37FPGATestHarness.EmptyNM37Config
  build="$OUT/board/$name"
  [[ -f "$jar" && ! -e "$OUT/board" ]] || { echo 'Require generator.jar and unused board output'; exit 2; }
  mkdir -p "$OUT/board"
  make -C "$ROOT/fpga" SUB_PROJECT=nm37 CONFIG=EmptyNM37Config \
    GENERATOR_CLASSPATH="$jar" -o "$jar" build_dir="$build" "$build/$name.vsrcs.f" > "$OUT/board/elaborate.log" 2>&1
  ;;
 *) echo 'Phases: build, tracker, store, unit, sim [4|16], elaborate. Experimental: no automatic implementation/export/programming.'; exit 2;;
esac
echo "COMPLETE: $phase (this phase only; not board acceptance)"
