# Standard attention: independent source-to-RTL reproduction

This is the **standard causal-attention development branch**, not the legacy
A150 d16/IFETCH flow exposed by `scripts/fsa.py`. The standard image has not yet
passed whole-board timing. These commands build and verify it; they do not
export an accepted bitstream or program a board. Existing designs/results must
remain in their own directories.

The validated hardware source is `33ae5412`; the commands below pin
`bd13f2b09ccb09ac28725b82fcb57765f158e6b8`, which adds documentation, evidence and
a frozen implementation launcher without changing hardware. These commits are
local-only. Until explicitly published, use a local repository or transferred
Git bundle containing them; do not expect GitHub to resolve them.

## 1. New checkout and locked dependencies

Choose new absolute paths. `REPO` is the existing repository, used read-only.

```bash
export REPO=/absolute/path/to/local/ICT-FSA
export WORK=/absolute/path/to/new-standard-attention-attempt01
export SRC="$WORK/source"
mkdir "$WORK"
git clone --no-hardlinks --no-checkout --no-recurse-submodules "$REPO" "$SRC"
git -C "$SRC" checkout --detach bd13f2b09ccb09ac28725b82fcb57765f158e6b8
cd "$SRC"
```

Restore 172 pinned repositories. With a populated local checkout (the validated
route), this copies Git objects without alternates or hardlinks; the old tree
is not modified:

```bash
export DEP_SOURCE=/absolute/path/to/existing/populated/checkout
python3 scripts/ict_deps.py --root "$SRC" --local-source "$DEP_SOURCE" \
  --report "$WORK/dependencies.json"
```

Alternatively omit `--local-source` to fetch the locked commits from their Git
remotes. That network route was not revalidated by the local-copy experiment.
A successful dependency report is not an assembly or hardware pass.

## 2. Explicit tools and constant-generation Python

The tested source assembly used OpenJDK17.0.21.1 and sbt1.8.2. Package/board
regeneration then used OpenJDK21.0.13.1, Scala2.13.16, Chisel6.7.0,
firtool1.75.0, Verilator5.020 and GCC13.3.0. This is separate from the legacy
README's JDK20/Verilator5.022 profile. Do not send JDK21 through the old sbt
parser merely because direct Scala generation succeeds with it.

```bash
export ASSEMBLY_JAVA_HOME=/absolute/path/to/jdk17
export GENERATION_JAVA_HOME=/absolute/path/to/jdk21
export RISCV=/absolute/path/to/riscv
export CHISEL_FIRTOOL_PATH=/absolute/path/to/circt/bin
export PATH=/absolute/path/to/verilator/bin:/usr/bin:$PATH
export FSA_VIVADO=/absolute/path/to/Vivado/2020.2/bin/vivado
export FSA_MAVEN_CACHE="$HOME/.cache/coursier/v1/https/repo1.maven.org/maven2"
export SBT_CACHE="$WORK/download-cache/sbt"
mkdir -p "$SBT_CACHE/ivy2" "$SBT_CACHE/global" "$SBT_CACHE/boot"
# SBT_CACHE may instead point at an existing shared download cache.
test -s "$RISCV/lib/libfesvr.a"
test -s "$RISCV/lib/libriscv.so"
"$ASSEMBLY_JAVA_HOME/bin/java" -version
"$GENERATION_JAVA_HOME/bin/java" -version
"$CHISEL_FIRTOOL_PATH/firtool" --version
verilator --version
g++ --version
"$FSA_VIVADO" -version
uv venv --python 3.13.14 "$WORK/constant-env"
uv pip install --python "$WORK/constant-env/bin/python" numpy==2.2.5
export FSA_CONST_PYTHON="$WORK/constant-env/bin/python"
```

Constant generation imports EasyFloat directly from the current source tree;
it does not need a separately installed historical EasyFloat. Model testing
requires the separate pinned Torch/Transformers environment documented in the
model guides. The simple constant environment is not that model environment.

## 3. Build a new generator JAR

The subshell confines strict Bash error handling to this command block; do not
set `set -e` in the interactive login shell. A failure retains logs/output.
Use another output attempt after diagnosis, not a fabricated success marker.

```bash
export ASSEMBLY_OUT="$WORK/assembly-attempt01"
(
  set -euo pipefail
  mkdir "$ASSEMBLY_OUT"
  export JAVA_HOME="$ASSEMBLY_JAVA_HOME"
  export PATH="$JAVA_HOME/bin:$PATH"
  unset JDK_JAVA_OPTIONS _JAVA_OPTIONS
  export JAVA_TOOL_OPTIONS='-Xmx8G -Xss8M -XX:ActiveProcessorCount=4 -Dsbt.supershell=false -Dsbt.server.forcestart=false -Dsbt.server.autostart=false'
  export SBT_OPTS="-Dsbt.ivy.home=$SBT_CACHE/ivy2 -Dsbt.global.base=$SBT_CACHE/global -Dsbt.boot.directory=$SBT_CACHE/boot -Dsbt.supershell=false -Dsbt.server.forcestart=false"
  git -C "$SRC" rev-parse HEAD > "$ASSEMBLY_OUT/source-commit.txt"
  java -version > "$ASSEMBLY_OUT/java-version.txt" 2>&1
  make -C "$SRC/fpga" SUB_PROJECT=nm37 CONFIG=EmptyNM37Config \
    GENERATOR_CLASSPATH="$ASSEMBLY_OUT/generator.jar" \
    "$ASSEMBLY_OUT/generator.jar" > "$ASSEMBLY_OUT/assembly.log" 2>&1
  sha256sum "$ASSEMBLY_OUT/generator.jar" > "$ASSEMBLY_OUT/generator.sha256"
)
```

Proceed only after the subshell exits0 and the JAR/hash exist. A JAR byte hash
can vary between rebuilds; compare generated hardware as well. The validated
source build took224 seconds for the sbt task on server48; this is not a runtime
promise for another machine.

## 4. Generate the standard-attention package and board

Explicitly override every historical tool/path default:

```bash
export FSA_TOOL_JAR="$ASSEMBLY_OUT/generator.jar"
export JAVA_HOME="$GENERATION_JAVA_HOME"
export PATH="$JAVA_HOME/bin:$PATH"
unset JAVA_TOOL_OPTIONS JDK_JAVA_OPTIONS _JAVA_OPTIONS
export PACKAGE="$WORK/standard-package-attempt01"
export TMPDIR="$WORK/generated"
mkdir "$TMPDIR"
```

`FSA_MAVEN_CACHE` must contain the Scala2.13.16 compiler/library/reflect and
Chisel6.7.0 compiler plugin downloaded during assembly. If your Coursier uses
a different repository-cache root, set that explicit root rather than copying
old compiled classes.

```bash
(
  set -euo pipefail
  cd "$SRC"
  bash prototypes/standard_attention/package_attention.sh "$PACKAGE" \
    2>&1 | tee "$WORK/package.log"
  bash prototypes/standard_attention/run_nm37_elaboration.sh "$PACKAGE" \
    2>&1 | tee "$WORK/elaboration.log"
)
export ELAB=$(sed -n 's/^Results: //p' "$WORK/elaboration.log")
python3 "$SRC/prototypes/standard_attention/audit_nm37_elaboration.py" "$ELAB"
```

Read the final package and elaboration messages, not only the `Results:` line.
The structural audit requires one16×16 standard PE array, control32 and
memory256/address34/localID2, and unchanged legacy hardware. The actual new-JAR
experiment produced byte-identical package, legacy/standard RTL and board IP
Tcl/SDC/configuration; see [evidence](clean-source-generator-review.md).

## 5. Functional and reset/startup simulation

Run serially here to keep resource use predictable. These are real RTL tests;
they do not access hardware or establish closed-loop pretrained inference.
Some test scripts place their new output under `/tmp` regardless of TMPDIR;
each prints its exact directory. Keep those directories and launch logs.

```bash
(
  set -euo pipefail
  cd "$SRC"
  bash prototypes/standard_attention/run_packaged_attention.sh "$PACKAGE" \
    2>&1 | tee "$WORK/core.log"
  bash prototypes/standard_attention/run_long_attention.sh "$PACKAGE" \
    2>&1 | tee "$WORK/long-context.log"
  bash prototypes/standard_attention/run_nm37_startup_path.sh "$ELAB" \
    2>&1 | tee "$WORK/startup.log"
)
```

Inspect terminal exit status and source-verification logs. The long-context
fixture covers64 ordered KV blocks each for a prefill-tail tile and one-token
decode at d128/KV1024. It is not a full1024-query model run. Full Qwen/DeepSeek
operand replay acceptance remains specific to each frozen package; it does not
feed RTL outputs into subsequent model layers.

## 6. Full board implementation, with a frozen driver

Requires NM37 device support/license and the tested Vivado2020.2_AR75986.
The new entry freezes its Bash body before the long child process starts:

```bash
(
  set -euo pipefail
  cd "$SRC"
  python3 prototypes/standard_attention/run_frozen_implementation.py "$ELAB" \
    2>&1 | tee "$WORK/implementation.log"
)
```

The launcher prints a frozen-driver evidence directory; its child prints the
separate implementation directory. Preserve both. In the implementation output,
review `design/obj/audit/{timing,route_status,drc,clocks,cdc,check_timing,exceptions}.txt`
and resource reports. Run `check_physical_timing.py` against `timing.txt` for
setup/hold/pulse summary checks; that parser explicitly does not claim complete
physical acceptance. **No accepted standard-attention bitstream exists yet.**
Do not use an old A150/IFETCH bitstream for these commands' model backend.

After a suitable image is physically accepted and manually programmed, follow
[the pinned-model board runner](pretrained-board-runner.md), including actual
FPGA participation accounting, numerical comparisons, teacher-forced and free
generation, then paired CPU/FPGA request measurements. Those remain outstanding.
