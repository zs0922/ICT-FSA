#!/usr/bin/env bash
set -euo pipefail
BITS=${FSA_VALUE_DATA_BITS:-64}
case "$BITS" in 64|256|512) ;; *) echo 'FSA_VALUE_DATA_BITS must be 64, 256 or 512' >&2; exit 2 ;; esac
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-attention-value-fetch.XXXXXX")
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
SOURCES=("$ROOT/generators/fsa/src/main/scala/fsa/frontend/AttentionValueFetch.scala" "$ROOT/prototypes/standard_attention/GenerateAttentionValueFetch.scala")
printf '%s\n' "$BITS" > "$OUT/data-bits.txt"
sha256sum "$JAR" "${SOURCES[@]}" "$ROOT/prototypes/standard_attention/test_attention_value_fetch.cpp" "$ROOT/prototypes/standard_attention/run_attention_value_fetch.sh" > "$OUT/source-sha256.txt"
java -cp "$CP" scala.tools.nsc.Main -classpath "$CP" -Xplugin:"$PLUGIN" \
 -d "$OUT/classes" "${SOURCES[@]}" > "$OUT/compile.log" 2>&1
java -Dfsa.valueFetchDataBits="$BITS" -cp "$OUT/classes:$CP" GenerateAttentionValueFetch "$OUT/rtl" > "$OUT/generate.log" 2>&1
verilator --assert --cc --exe --build -j 4 --top-module AttentionValueFetch \
 -CFLAGS "-fno-fast-math -ffp-contract=off -DFSA_VALUE_DATA_BITS=$BITS" --Mdir "$OUT/model" "$OUT"/rtl/*.sv \
 "$ROOT/prototypes/standard_attention/test_attention_value_fetch.cpp" > "$OUT/build.log" 2>&1
"$OUT/model/VAttentionValueFetch" | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
