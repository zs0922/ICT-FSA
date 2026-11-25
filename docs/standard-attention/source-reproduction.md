# Standard attention: independent source-to-RTL reproduction

This is the **standard causal-attention development branch**, not the legacy
A150 d16/IFETCH flow exposed by `scripts/fsa.py`. The current bank-swap candidate passes whole-board routed setup, hold and
pulse timing. These commands build and verify it and provide an explicit
experimental export step; they never program a board or certify model acceptance. Existing designs/results must
remain in their own directories.

The commands below pin `fa8d586c533398c2ed31a66bf5ef022d1d6d5975`, including
the bank-swap RTL and generated-reset tests. Clean generator assembly was
independently validated at `33ae5412`; the new bank-swap implementation uses that
newly assembled JAR with its own generated SV package, not a historical JAR
fallback. These commits are local-only. Use a local repository or transferred
Git bundle containing them; do not expect GitHub to resolve them.

## 1. New checkout and locked dependencies

Choose new absolute paths. `REPO` is the existing repository, used read-only.

```bash
export REPO=/absolute/path/to/local/ICT-FSA
export WORK=/absolute/path/to/new-standard-attention-attempt01
export SRC="$WORK/source"
mkdir "$WORK"
git clone --no-hardlinks --no-checkout --no-recurse-submodules "$REPO" "$SRC"
git -C "$SRC" checkout --detach fa8d586c533398c2ed31a66bf5ef022d1d6d5975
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
memory256/address34/localID2, and unchanged legacy hardware. The clean-JAR equivalence experiment used the preceding PV-prefetch package
and produced byte-identical generated hardware there; see
[evidence](clean-source-generator-review.md). The current bank-swap package has
separate elaboration, simulation and physical evidence; it is not byte-identical
to that predecessor.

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
physical acceptance. The current bank-swap image has passed experimental routed/export checks and bounded board tests; a new reproduction still needs its own reports, not inherited acceptance.
Do not use an old A150/IFETCH bitstream for these commands' model backend.

After a suitable image is physically accepted and manually programmed, follow
[the pinned-model board runner](pretrained-board-runner.md), including actual
FPGA participation accounting, numerical comparisons, teacher-forced and free
generation, then paired CPU/FPGA request measurements. Existing bounded results are in [board-results-151.md](board-results-151.md); they do not automatically certify a newly generated bitstream.

## 7. Export an experimental image from the completed routed checkpoint

Use the **implementation directory printed by step6**, not ELAB or a legacy
A150 build. Read [the current CDC review](bank-swap-cdc-review.md). Retain its
reset/calibration and untested board-recovery limits. Export is not programming,
a production release, or proof of model numerical correctness.

```bash
export IMPL=/absolute/path/printed/by/the/implementation/driver
export DCP="$IMPL/design/obj/post_route.dcp"
export BITS="$WORK/standard-bits-experimental-attempt01"
export BIT="$BITS/STANDARD-ATTENTION-A150-APB100_EXPERIMENTAL.bit"
(
  set -euo pipefail
  test -f "$DCP"
  mkdir "$BITS"  # fails if an old result directory already exists
  sha256sum "$DCP" > "$BITS/checkpoint.sha256"
  cp "$SRC/scripts/ict/export.tcl" "$BITS/export.tcl"
  "$FSA_VIVADO" -mode batch -log "$BITS/vivado.log" -journal "$BITS/vivado.jou" \
    -source "$BITS/export.tcl" -tclargs "$DCP" "$BITS" 150 "$BIT"
  sha256sum --check "$BITS/checkpoint.sha256"
  test -s "$BIT"
  (cd "$BITS" && sha256sum STANDARD-ATTENTION-A150-APB100_EXPERIMENTAL.bit export.tcl > SHA256SUMS)
)
```

Vivado regenerates reports, checks global/DUT setup/hold, pulse width and DRC,
then writes the image. A failed command or merely existing `.bit` is not a
successful export: inspect terminal exit status, the timing reports and log.
Keep the frozen package/source hashes and original implementation `inputs.json`
with these artifacts. The standard backend uses its SA01 descriptor ABI at
0x9000; do not run the old `fsa.py`/legacy attention runner against this image.
Manual loading and actual device/workspace confirmation precede the linked
pretrained board runner. No new board result is claimed by this section.

## 8. Keep hardware and host-runtime source pins explicit

The hardware build above pins `fa8d586c533398c2ed31a66bf5ef022d1d6d5975`.
The actual151 baseline host runtime uses `e1516238`, which adds the dedicated
attention gate. The prepared-GQA candidate uses `255c05b1`. These are different
source milestones; do not assume all later host entry points exist in the hardware
checkout. Do not use the default branch's legacy runner on SA01.

Create a separate host checkout from the same local repository (commits remain
local-only), preserving the hardware source/build:

```bash
export HOST_SRC="$WORK/host-baseline-source"
git clone --no-hardlinks --no-checkout --no-recurse-submodules "$REPO" "$HOST_SRC"
git -C "$HOST_SRC" checkout --detach e1516238
# In the board-runner instructions, use this HOST_SRC as SRC.
# Python/model environment: pretrained-board-runner.md and pinned snapshot locks.
```

The actual frozen151 baseline runtime directory is
`/home/zhangsi/ICT-FSA/standard-attention-runtime-e1516238`. Its eight-case attention
runner and model runner are exercised, with model/dependency hashes and exact
bitstream provenance retained. It is a staged runtime subset, not a hardware
build tree. The optimization candidate is independently staged at
`/home/zhangsi/ICT-FSA/standard-attention-runtime-255c05b1`; do not overwrite the
baseline directory or switch its source while a test is running.

[Expanded baseline protocol](expanded-baseline.md) defines metrics and the six
workloads. [Candidate acceptance](host-prepared-gqa.md) describes the serial
gate and remaining A/B review. Only host packing/GQA preparation differs; neither
flow automatically programs or resets the FPGA.
