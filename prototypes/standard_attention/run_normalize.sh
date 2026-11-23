#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SEED=${FSA_NORMALIZE_SEED:-true}
STAGES=${FSA_NORMALIZE_FMA_STAGES:-0}
PRODUCT_STAGES=${FSA_NORMALIZE_PRODUCT_STAGES:-0}
case "$PRODUCT_STAGES" in 0) PRODUCT_DEFINE=;; 2) PRODUCT_DEFINE=-DFSA_NORMALIZE_PRODUCT_PIPELINE;; *) echo 'product stages must be 0 or 2' >&2; exit 2;; esac
case "$STAGES" in 0|2) ;; *) echo "Invalid reciprocal FMA stages: $STAGES" >&2; exit 2;; esac
case "$SEED" in true) DEFINE=;; false|default) DEFINE=-DLEGACY_SEED;; *) echo "Invalid seed: $SEED" >&2; exit 2;; esac
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-normalize.XXXXXX")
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
SOURCES=("$ROOT"/generators/easyfloat/src/main/scala/easyfloat/*.scala
 "$ROOT/prototypes/standard_attention/GenerateNormalize.scala")
sha256sum "$JAR" "${SOURCES[@]}" "$ROOT/generators/easyfloat/fp_consts.py" "$ROOT"/generators/easyfloat/pyeasyfloat/*.py "$ROOT/prototypes/standard_attention/normalize.sv" "$ROOT/prototypes/standard_attention/test_normalize.cpp" "$ROOT/prototypes/standard_attention/run_normalize.sh" > "$OUT/source-sha256.txt"
java -cp "$CP" scala.tools.nsc.Main -Ymacro-annotations -classpath "$CP" -Xplugin:"$PLUGIN" \
 -d "$OUT/classes" "${SOURCES[@]}" > "$OUT/compile.log" 2>&1
cd "$ROOT"
printf '%s\n' "$SEED" > "$OUT/seed.txt"
printf '%s\n' "$STAGES" > "$OUT/reciprocal-fma-stages.txt"
printf '%s\n' "$PRODUCT_STAGES" > "$OUT/product-fma-stages.txt"
java -Dfsa.normalizeProductStages="$PRODUCT_STAGES" -Dfsa.normalizeSeed="$SEED" -Dfsa.normalizeFmaStages="$STAGES" -cp "$OUT/classes:$CP" GenerateNormalize "$OUT/rtl" > "$OUT/generate.log" 2>&1
verilator $PRODUCT_DEFINE --assert --cc --exe --build -j 4 --top-module normalize \
 -CFLAGS "-fno-fast-math -ffp-contract=off $DEFINE -DFSA_RECIPROCAL_FMA_STAGES=$STAGES $PRODUCT_DEFINE" --Mdir "$OUT/model" "$OUT"/rtl/*.sv \
 "$ROOT/prototypes/standard_attention/normalize.sv" \
 "$ROOT/prototypes/standard_attention/test_normalize.cpp" > "$OUT/build.log" 2>&1
"$OUT/model/Vnormalize" | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
