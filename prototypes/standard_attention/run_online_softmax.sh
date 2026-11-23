#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PIECES=${FSA_ONLINE_EXP_PIECES:-64}
PIPELINE=${FSA_ONLINE_INTERNAL_PIPELINE:-false}
case "$PIPELINE" in false) FLAGS=;; true) FLAGS=-DFSA_ONLINE_INTERNAL_PIPELINE;; *) echo 'pipeline must be true or false' >&2; exit 2;; esac
case "$PIECES" in 8|64) ;; *) echo 'FSA_ONLINE_EXP_PIECES must be 8 or 64' >&2; exit 2 ;; esac
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-online-softmax.XXXXXX")
JAR=${FSA_TOOL_JAR:-/home/zhangsi/tmp/FSA-m1/inst-fetch-resetfix02/generator.jar}
MAVEN=${FSA_MAVEN_CACHE:-$HOME/.cache/coursier/v1/https/repo1.maven.org/maven2}
SCALA="$MAVEN/org/scala-lang"
PLUGIN="$MAVEN/org/chipsalliance/chisel-plugin_2.13.16/6.7.0/chisel-plugin_2.13.16-6.7.0.jar"
CP="$SCALA/scala-compiler/2.13.16/scala-compiler-2.13.16.jar:$SCALA/scala-library/2.13.16/scala-library-2.13.16.jar:$SCALA/scala-reflect/2.13.16/scala-reflect-2.13.16.jar:$JAR"
export CHISEL_FIRTOOL_PATH=${CHISEL_FIRTOOL_PATH:-/home/zhangsi/circt/bin}
printf 'Results: %s\n' "$OUT"
mkdir "$OUT/classes" "$OUT/rtl"
printf '%s\n' "$PIECES" > "$OUT/exp-pieces.txt"
printf '%s\n' "$PIPELINE" > "$OUT/internal-pipeline.txt"
{ java -version; verilator --version; g++ --version; "$CHISEL_FIRTOOL_PATH/firtool" --version; } > "$OUT/versions.txt" 2>&1
sha256sum "$PLUGIN" "$SCALA/scala-compiler/2.13.16/scala-compiler-2.13.16.jar" > "$OUT/compiler-sha256.txt"
SOURCES=("$ROOT"/generators/easyfloat/src/main/scala/easyfloat/*.scala
 "$ROOT/prototypes/standard_attention/GenerateOnlineSoftmax.scala")
sha256sum "$JAR" "${SOURCES[@]}" "$ROOT/generators/easyfloat/fp_consts.py" "$ROOT"/generators/easyfloat/pyeasyfloat/*.py "$ROOT/prototypes/standard_attention/online_softmax.sv" "$ROOT/prototypes/standard_attention/test_online_softmax.cpp" "$ROOT/prototypes/standard_attention/run_online_softmax.sh" > "$OUT/source-sha256.txt"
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
java -Dfsa.onlinePipeline="$PIPELINE" -Dfsa.onlineExpPieces="$PIECES" -cp "$OUT/classes:$CP" GenerateOnlineSoftmax "$OUT/rtl" > "$OUT/generate.log" 2>&1
verilator $FLAGS --assert --cc --exe --build -j 4 --top-module online_softmax \
 -CFLAGS "-fno-fast-math -ffp-contract=off -DFSA_ONLINE_EXP_PIECES=$PIECES $FLAGS" --Mdir "$OUT/model" "$OUT"/rtl/*.sv \
 "$ROOT/prototypes/standard_attention/online_softmax.sv" \
 "$ROOT/prototypes/standard_attention/test_online_softmax.cpp" > "$OUT/build.log" 2>&1
"$OUT/model/Vonline_softmax" | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
