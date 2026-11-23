#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-controller-finalize.XXXXXX")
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
 "$ROOT"/generators/fsa/src/main/scala/fsa/{FSA,Accumulator,BankedSRAM,InputDelayer,MatrixEngineController,ExecutionPlan,ControlGen}.scala
 "$ROOT"/generators/fsa/src/main/scala/fsa/isa/*.scala
 "$ROOT"/generators/fsa/src/main/scala/fsa/utils/*.scala
 "$ROOT/generators/fsa/src/main/scala/fsa/frontend/Semaphores.scala"
 "$ROOT/prototypes/standard_attention/GenerateControllerScore.scala"
 "$ROOT/prototypes/standard_attention/GenerateControllerFinalize.scala"
)
sha256sum "$JAR" "${SOURCES[@]}" "$ROOT/generators/easyfloat/fp_consts.py" "$ROOT"/generators/easyfloat/pyeasyfloat/*.py "$ROOT/prototypes/standard_attention/score_tile.sv" "$ROOT/prototypes/standard_attention/score_capture.sv" "$ROOT/prototypes/standard_attention/controller_score_capture.sv" "$ROOT/prototypes/standard_attention/test_controller_finalize.cpp" "$ROOT/prototypes/standard_attention/run_controller_finalize.sh" "$ROOT/prototypes/standard_attention/score_finalize.sv" "$ROOT/prototypes/standard_attention/controller_score_finalize.sv" > "$OUT/source-sha256.txt"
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
java -cp "$OUT/classes:$CP" GenerateControllerFinalize "$OUT/rtl" > "$OUT/generate.log" 2>&1
verilator --assert --cc --exe --build -j 4 --top-module controller_score_finalize -DFSA_INTEGRATED_FINALIZE \
 -CFLAGS "-fno-fast-math -ffp-contract=off" --Mdir "$OUT/model" "$OUT"/rtl/*.sv \
 "$ROOT/prototypes/standard_attention/score_tile.sv" \
 "$ROOT/prototypes/standard_attention/score_capture.sv" \
 "$ROOT/prototypes/standard_attention/controller_score_capture.sv" \
 "$ROOT/prototypes/standard_attention/score_finalize.sv" \
 "$ROOT/prototypes/standard_attention/controller_score_finalize.sv" \
 "$ROOT/prototypes/standard_attention/test_controller_finalize.cpp" > "$OUT/build.log" 2>&1
"$OUT/model/Vcontroller_score_finalize" | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
