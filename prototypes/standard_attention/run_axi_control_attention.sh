#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PIECES=${FSA_ONLINE_EXP_PIECES:-64}
case "$PIECES" in 64) ;; *) echo 'Integrated controller acceptance requires 64 EXP2 pieces; use run_online_softmax.sh for the standalone 8/64 comparison' >&2; exit 2 ;; esac
OUT=$(mktemp -d "${TMPDIR:-/tmp}/fsa-axi-control-attention.XXXXXX")
JAR=${FSA_TOOL_JAR:-/home/zhangsi/tmp/FSA-m1/inst-fetch-resetfix02/generator.jar}
MAVEN=${FSA_MAVEN_CACHE:-$HOME/.cache/coursier/v1/https/repo1.maven.org/maven2}
SCALA="$MAVEN/org/scala-lang"
PLUGIN="$MAVEN/org/chipsalliance/chisel-plugin_2.13.16/6.7.0/chisel-plugin_2.13.16-6.7.0.jar"
CP="$SCALA/scala-compiler/2.13.16/scala-compiler-2.13.16.jar:$SCALA/scala-library/2.13.16/scala-library-2.13.16.jar:$SCALA/scala-reflect/2.13.16/scala-reflect-2.13.16.jar:$JAR"
export CHISEL_FIRTOOL_PATH=${CHISEL_FIRTOOL_PATH:-/home/zhangsi/circt/bin}
printf 'Results: %s\n' "$OUT"
mkdir "$OUT/classes" "$OUT/rtl"
printf '%s\n' "$PIECES" > "$OUT/exp-pieces.txt"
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
 "$ROOT/prototypes/standard_attention/GenerateOnlineSoftmax.scala"
 "$ROOT/prototypes/standard_attention/GenerateControllerOnline.scala"
 "$ROOT/prototypes/standard_attention/GeneratePVArithmetic.scala"
 "$ROOT/prototypes/standard_attention/GenerateNormalize.scala"
 "$ROOT/prototypes/standard_attention/GenerateControllerAttention.scala"
 "$ROOT/prototypes/standard_attention/GenerateMemoryControllerAttention.scala"
 "$ROOT/generators/fsa/src/main/scala/fsa/frontend/AttentionValueFetch.scala"
 "$ROOT/generators/fsa/src/main/scala/fsa/frontend/AttentionOutputWrite.scala"
 "$ROOT/prototypes/standard_attention/GenerateWritebackControllerAttention.scala"
 "$ROOT/generators/fsa/src/main/scala/fsa/frontend/AttentionQKFetch.scala"
 "$ROOT/prototypes/standard_attention/GenerateAutonomousAttention.scala"
)
sha256sum "$ROOT/prototypes/standard_attention/attention_control_bridge.sv" "$ROOT/prototypes/standard_attention/axi_control_attention.sv" "$ROOT/prototypes/standard_attention/attention_board_guard.sv" "$ROOT/prototypes/standard_attention/attention_startup_guard.sv" "$ROOT/prototypes/standard_attention/attention_write_id_guard.sv" "$JAR" "${SOURCES[@]}" "$ROOT/generators/easyfloat/fp_consts.py" "$ROOT"/generators/easyfloat/pyeasyfloat/*.py "$ROOT/prototypes/standard_attention/score_tile.sv" "$ROOT/prototypes/standard_attention/score_capture.sv" "$ROOT/prototypes/standard_attention/controller_score_capture.sv" "$ROOT/prototypes/standard_attention/test_axi_control_attention.cpp" "$ROOT/prototypes/standard_attention/run_axi_control_attention.sh" "$ROOT/prototypes/standard_attention/attention_shared_read.sv" "$ROOT/prototypes/standard_attention/shared_autonomous_attention.sv" "$ROOT/prototypes/standard_attention/guarded_mmio_attention.sv" "$ROOT/prototypes/standard_attention/score_finalize.sv" "$ROOT/prototypes/standard_attention/controller_score_finalize.sv" "$ROOT/prototypes/standard_attention/online_softmax.sv" "$ROOT/prototypes/standard_attention/controller_online_softmax.sv" "$ROOT/prototypes/standard_attention/controller_attention.sv" "$ROOT/prototypes/standard_attention/pv_accumulate.sv" "$ROOT/prototypes/standard_attention/normalize.sv" "$ROOT/prototypes/standard_attention/memory_controller_attention.sv" "$ROOT/prototypes/standard_attention/writeback_controller_attention.sv" "$ROOT/prototypes/standard_attention/autonomous_attention.sv" "$ROOT/prototypes/standard_attention/attention_mmio.sv" "$ROOT/prototypes/standard_attention/attention_metrics.sv" > "$OUT/source-sha256.txt"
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
java -Dfsa.onlineExpPieces="$PIECES" -cp "$OUT/classes:$CP" GenerateAutonomousAttention "$OUT/rtl" > "$OUT/generate.log" 2>&1
verilator --assert --cc --exe --build -j 4 --top-module axi_control_attention -DFSA_INTEGRATED_FINALIZE -DFSA_INTEGRATED_ONLINE -DFSA_INTEGRATED_PV -DFSA_NORMALIZE_PRODUCT_PIPELINE \
 -CFLAGS "-fno-fast-math -ffp-contract=off -DFSA_ONLINE_EXP_PIECES=$PIECES" --Mdir "$OUT/model" "$OUT"/rtl/*.sv \
 "$ROOT/prototypes/standard_attention/score_tile.sv" \
 "$ROOT/prototypes/standard_attention/score_capture.sv" \
 "$ROOT/prototypes/standard_attention/controller_score_capture.sv" \
 "$ROOT/prototypes/standard_attention/score_finalize.sv" \
 "$ROOT/prototypes/standard_attention/controller_score_finalize.sv" \
 "$ROOT/prototypes/standard_attention/online_softmax.sv" \
 "$ROOT/prototypes/standard_attention/controller_online_softmax.sv" \
 "$ROOT/prototypes/standard_attention/pv_accumulate.sv" \
 "$ROOT/prototypes/standard_attention/normalize.sv" \
 "$ROOT/prototypes/standard_attention/controller_attention.sv" \
 "$ROOT/prototypes/standard_attention/memory_controller_attention.sv" \
 "$ROOT/prototypes/standard_attention/writeback_controller_attention.sv" \
 "$ROOT/prototypes/standard_attention/autonomous_attention.sv" \
 "$ROOT/prototypes/standard_attention/attention_shared_read.sv" \
 "$ROOT/prototypes/standard_attention/shared_autonomous_attention.sv" \
 "$ROOT/prototypes/standard_attention/guarded_mmio_attention.sv" \
 "$ROOT/prototypes/standard_attention/attention_control_bridge.sv" \
 "$ROOT/prototypes/standard_attention/axi_control_attention.sv" \
 "$ROOT/prototypes/standard_attention/attention_board_guard.sv" \
 "$ROOT/prototypes/standard_attention/attention_startup_guard.sv" \
 "$ROOT/prototypes/standard_attention/attention_write_id_guard.sv" \
 "$ROOT/prototypes/standard_attention/attention_mmio.sv" "$ROOT/prototypes/standard_attention/attention_metrics.sv" \
 "$ROOT/prototypes/standard_attention/test_axi_control_attention.cpp" > "$OUT/build.log" 2>&1
(cd "$OUT" && "$OUT/model/Vaxi_control_attention") | tee "$OUT/test.log"
sha256sum -c "$OUT/source-sha256.txt" > "$OUT/source-verification.log"
