#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
if [ "$#" != 1 ]; then echo 'Usage: bash run_nm37_elaboration.sh <freshly generated attention package>' >&2; exit 2; fi
PACKAGE=$(realpath "$1")
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-nm37-attention-elaboration.XXXXXX")
printf 'Results: %s\n' "$OUT"
JAR=${FSA_TOOL_JAR:-/home/zhangsi/tmp/FSA-m1/inst-fetch-resetfix02/generator.jar}
MAVEN=${FSA_MAVEN_CACHE:-$HOME/.cache/coursier/v1/https/repo1.maven.org/maven2}
SCALA="$MAVEN/org/scala-lang"
PLUGIN="$MAVEN/org/chipsalliance/chisel-plugin_2.13.16/6.7.0/chisel-plugin_2.13.16-6.7.0.jar"
CP="$SCALA/scala-compiler/2.13.16/scala-compiler-2.13.16.jar:$SCALA/scala-library/2.13.16/scala-library-2.13.16.jar:$SCALA/scala-reflect/2.13.16/scala-reflect-2.13.16.jar:$JAR"
export CHISEL_FIRTOOL_PATH=${CHISEL_FIRTOOL_PATH:-/home/zhangsi/circt/bin}
{ java -version; "$CHISEL_FIRTOOL_PATH/firtool" --version; } > "$OUT/versions.txt" 2>&1
cd "$ROOT"
mapfile -t SOURCES < <(rg --files generators/fsa/src/main/scala generators/easyfloat/src/main/scala fpga/src/main/scala/nm37 fpga/src/main/scala/u280 -g '*.scala' | sort)
SOURCES+=(prototypes/standard_attention/GenerateNM37BoardCheck.scala)
sha256sum "$JAR" "$PLUGIN" "$SCALA/scala-compiler/2.13.16/scala-compiler-2.13.16.jar" "$SCALA/scala-library/2.13.16/scala-library-2.13.16.jar" "$SCALA/scala-reflect/2.13.16/scala-reflect-2.13.16.jar" generators/easyfloat/fp_consts.py generators/easyfloat/pyeasyfloat/*.py "$PACKAGE/manifest.json" "$PACKAGE/standard_attention_core.sv" "${SOURCES[@]}" "$0" > "$OUT/source-sha256.txt"
mkdir "$OUT/classes" "$OUT/baseline-classes" "$OUT/baseline-src" "$OUT/bin"
java -cp "$CP" scala.tools.nsc.Main -Ymacro-annotations -classpath "$CP" -Xplugin:"$PLUGIN" -d "$OUT/classes" "${SOURCES[@]}" > "$OUT/compile.log" 2>&1
# Compare default legacy hardware against the parent integration checkpoint.
for file in Configs TestHarness; do
 git show "0214d40b:fpga/src/main/scala/nm37/$file.scala" > "$OUT/baseline-src/$file.scala"
done
sha256sum "$OUT"/baseline-src/*.scala > "$OUT/baseline-source-sha256.txt"
java -cp "$CP" scala.tools.nsc.Main -Ymacro-annotations -classpath "$OUT/classes:$CP" -Xplugin:"$PLUGIN" -d "$OUT/baseline-classes" "$OUT"/baseline-src/*.scala > "$OUT/baseline-compile.log" 2>&1
export FSA_CONST_PYTHON=${FSA_CONST_PYTHON:-/home/zhangsi/tmp/FSA-m1/a150-llm-backend/generators/fsa/python/.venv/bin/python}
export FSA_CONST_ROOT="$ROOT"
cat > "$OUT/bin/uv" <<'SHIM'
#!/usr/bin/env bash
set -euo pipefail
if [ "$#" -lt 4 ] || [ "$1" != run ] || [ "$2" != --project ] || [ "$3" != generators/easyfloat ] || [ "$4" != "$FSA_CONST_ROOT/generators/easyfloat/fp_consts.py" ]; then
 echo 'Unsupported uv invocation during isolated elaboration' >&2; exit 2
fi
shift 3
exec "$FSA_CONST_PYTHON" "$@"
SHIM
chmod +x "$OUT/bin/uv"
export PATH="$OUT/bin:$PATH"
for mode in baseline legacy standard; do
 dir="$OUT/$mode";mkdir "$dir"
 config=EmptyNM37Config
 classpath="$OUT/classes:$CP"
 options=()
 if [ "$mode" = baseline ]; then classpath="$OUT/baseline-classes:$classpath"; fi
 if [ "$mode" = standard ]; then
   config=StandardAttentionNM37Config
   options+=("-Dfsa.standardAttentionRTL=$PACKAGE")
 fi
 java -Xmx16G -Xss8M -XX:ActiveProcessorCount=8 \
   -Dfsa.pePipeline=true -Dfsa.pipelineConservative=false -Dfsa.fanoutSplit=false \
   -Dfsa.nm37MHz=150 -Dfsa.instructionFetch=true "${options[@]}" \
   -cp "$classpath" GenerateNM37BoardCheck --target-dir "$dir" --name design \
   --top-module chipyard.fpga.nm37.NM37FPGATestHarness \
   --legacy-configs "chipyard.fpga.nm37:$config" > "$dir/generate.log" 2>&1
 "$CHISEL_FIRTOOL_PATH/firtool" --format=fir --verify-each=true \
   --disable-annotation-classless --disable-annotation-unknown \
   --annotation-file="$dir/design.anno.json" --split-verilog \
   -o "$dir/rtl" "$dir/design.fir" > "$dir/firtool.log" 2>&1
done
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
echo 'PASS: current baseline/legacy/standard elaboration and RTL lowering; structural review still required' | tee "$OUT/test.log"
