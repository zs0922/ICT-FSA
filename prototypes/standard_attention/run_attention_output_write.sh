#!/usr/bin/env bash
set -euo pipefail
BITS=${FSA_OUTPUT_DATA_BITS:-256}
case "$BITS" in 256) ;; *) echo 'FSA_OUTPUT_DATA_BITS must be 256' >&2; exit 2 ;; esac
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-attention-output-write.XXXXXX")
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
SOURCES=("$ROOT/generators/fsa/src/main/scala/fsa/frontend/AttentionOutputWrite.scala" "$ROOT/prototypes/standard_attention/GenerateAttentionOutputWrite.scala")
printf '%s\n' "$BITS" > "$OUT/data-bits.txt"
sha256sum "$JAR" "${SOURCES[@]}" "$ROOT/prototypes/standard_attention/test_attention_output_write.cpp" "$ROOT/prototypes/standard_attention/run_attention_output_write.sh" > "$OUT/source-sha256.txt"
java -cp "$CP" scala.tools.nsc.Main -classpath "$CP" -Xplugin:"$PLUGIN" \
 -d "$OUT/classes" "${SOURCES[@]}" > "$OUT/compile.log" 2>&1
java -Dfsa.outputWriteDataBits="$BITS" -cp "$OUT/classes:$CP" GenerateAttentionOutputWrite "$OUT/rtl" > "$OUT/generate.log" 2>&1
verilator --assert --cc --exe --build -j 4 --top-module AttentionOutputWrite \
 -CFLAGS "-fno-fast-math -ffp-contract=off -DFSA_OUTPUT_DATA_BITS=$BITS" --Mdir "$OUT/model" "$OUT"/rtl/*.sv \
 "$ROOT/prototypes/standard_attention/test_attention_output_write.cpp" > "$OUT/build.log" 2>&1
"$OUT/model/VAttentionOutputWrite" "$OUT/writer-output.bin" | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
