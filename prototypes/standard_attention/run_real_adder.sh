#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-real-adder.XXXXXX")
JAR=${FSA_TOOL_JAR:-/home/zhangsi/tmp/FSA-m1/inst-fetch-resetfix02/generator.jar}
MAVEN=${FSA_MAVEN_CACHE:-$HOME/.cache/coursier/v1/https/repo1.maven.org/maven2}
SCALA="$MAVEN/org/scala-lang"
PLUGIN="$MAVEN/org/chipsalliance/chisel-plugin_2.13.16/6.7.0/chisel-plugin_2.13.16-6.7.0.jar"
CP="$SCALA/scala-compiler/2.13.16/scala-compiler-2.13.16.jar:$SCALA/scala-library/2.13.16/scala-library-2.13.16.jar:$SCALA/scala-reflect/2.13.16/scala-reflect-2.13.16.jar:$JAR"
export CHISEL_FIRTOOL_PATH=${CHISEL_FIRTOOL_PATH:-/home/zhangsi/circt/bin}
printf 'Results: %s\n' "$OUT"
mkdir "$OUT/classes" "$OUT/rtl"
{ java -version; verilator --version; g++ --version; "$CHISEL_FIRTOOL_PATH/firtool" --version; } > "$OUT/versions.txt" 2>&1
sha256sum "$PLUGIN" "$SCALA/scala-compiler/2.13.16/scala-compiler-2.13.16.jar" > "$OUT/compiler-sha256.txt"
sha256sum "$JAR" "$ROOT"/generators/easyfloat/src/main/scala/easyfloat/*.scala > "$OUT/source-sha256.txt"
# Current source classes precede bootstrap JAR in generation classpath.
java -cp "$CP" scala.tools.nsc.Main -classpath "$CP" -Xplugin:"$PLUGIN" \
 -d "$OUT/classes" "$ROOT"/generators/easyfloat/src/main/scala/easyfloat/*.scala \
 "$ROOT/prototypes/standard_attention/GenerateScoreAdder.scala" > "$OUT/compile.log" 2>&1
java -cp "$OUT/classes:$CP" GenerateScoreAdder "$OUT/rtl" > "$OUT/generate.log" 2>&1
verilator --cc --exe --build -j 4 --top-module real_score_capture \
 --Mdir "$OUT/model" "$OUT"/rtl/*.sv \
 "$ROOT/prototypes/standard_attention/score_tile.sv" \
 "$ROOT/prototypes/standard_attention/score_capture.sv" \
 "$ROOT/prototypes/standard_attention/real_score_capture.sv" \
 "$ROOT/prototypes/standard_attention/test_real_capture.cpp" > "$OUT/build.log" 2>&1
"$OUT/model/Vreal_score_capture" | tee "$OUT/test.log"
