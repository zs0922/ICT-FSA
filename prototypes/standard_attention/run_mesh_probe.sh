#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-mesh-probe.XXXXXX")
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
 "$ROOT"/generators/fsa/src/main/scala/fsa/arithmetic/*.scala
 "$ROOT"/generators/fsa/src/main/scala/fsa/sa/{PE,CMP,SystolicArray}.scala
 "$ROOT/prototypes/standard_attention/GenerateMeshProbe.scala")
sha256sum "$JAR" "${SOURCES[@]}" "$ROOT/generators/easyfloat/fp_consts.py" "$ROOT"/generators/easyfloat/pyeasyfloat/*.py > "$OUT/source-sha256.txt"
java -cp "$CP" scala.tools.nsc.Main -Ymacro-annotations -classpath "$CP" -Xplugin:"$PLUGIN" \
 -d "$OUT/classes" "${SOURCES[@]}" > "$OUT/compile.log" 2>&1
cd "$ROOT"
# PyFPConst invokes uv for constants. Use an isolated strict shim to execute the
# SAME current fp_consts.py with an already installed NumPy interpreter, avoiding
# dependency/network mutations during elaboration. No constants are substituted.
export FSA_CONST_PYTHON=${FSA_CONST_PYTHON:-/home/zhangsi/tmp/FSA-m1/a150-llm-backend/generators/fsa/python/.venv/bin/python}
export FSA_CONST_ROOT="$ROOT"
"$FSA_CONST_PYTHON" -c 'import sys,numpy; print(sys.version); print(numpy.__version__)' > "$OUT/constant-python.log"
mkdir "$OUT/bin"
cat > "$OUT/bin/uv" <<'SHIM'
#!/usr/bin/env bash
set -euo pipefail
if [ "$#" -lt 4 ] || [ "$1" != run ] || [ "$2" != --project ] || [ "$3" != generators/easyfloat ] || [ "$4" != "$FSA_CONST_ROOT/generators/easyfloat/fp_consts.py" ]; then
 echo 'Unsupported uv invocation in isolated constant generation' >&2; exit 2
fi
shift 3
exec "$FSA_CONST_PYTHON" "$@"
SHIM
chmod +x "$OUT/bin/uv"
export PATH="$OUT/bin:$PATH"
mkdir "$OUT/default4"
java -cp "$OUT/classes:$CP" GenerateDefaultMesh "$OUT/default4" 4 > "$OUT/default4.log" 2>&1
if rg -q 'score_probe' "$OUT/default4"/*.sv; then
 echo 'ERROR: default array unexpectedly exposes score_probe' >&2; exit 1
fi
printf 'PASS: default mesh emits no score_probe interface\n' | tee "$OUT/default-test.log"
for SIZE in 4 16; do
 mkdir "$OUT/rtl$SIZE"
 java -cp "$OUT/classes:$CP" GenerateMeshProbe "$OUT/rtl$SIZE" "$SIZE" > "$OUT/generate$SIZE.log" 2>&1
 verilator --cc --exe --build -j 4 --top-module MeshProbe \
  -CFLAGS "-DMESH_SIZE=$SIZE" --Mdir "$OUT/model$SIZE" "$OUT"/rtl$SIZE/*.sv \
  "$ROOT/prototypes/standard_attention/test_mesh_probe.cpp" > "$OUT/build$SIZE.log" 2>&1
 "$OUT/model$SIZE/VMeshProbe" | tee "$OUT/test$SIZE.log"
done
