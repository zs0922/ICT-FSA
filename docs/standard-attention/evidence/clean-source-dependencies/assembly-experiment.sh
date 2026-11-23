#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/zhangsi/tmp/FSA-m1/standard-clean-source01
OUT=/tmp/fsa-standard-clean-assembly01
mkdir "$OUT"
trap 'rc=$?; printf "%s\n" "$rc" > "$OUT/exit-code.txt"' EXIT
python3 - <<'PY'
import json
from pathlib import Path
p=Path('/tmp/fsa-standard-clean-dependencies01.json')
r=json.loads(p.read_text())
assert r['count']==172 and not r['plan_only']
assert r['root_commit'].startswith('33ae5412')
PY
export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
export PATH="$JAVA_HOME/bin:$PATH"
export RISCV=/home/zhangsi/riscv
unset JDK_JAVA_OPTIONS _JAVA_OPTIONS
export JAVA_TOOL_OPTIONS='-Xmx8G -Xss8M -XX:ActiveProcessorCount=4 -Dsbt.supershell=false -Dsbt.server.forcestart=false -Dsbt.server.autostart=false'
export SBT_OPTS="-Dsbt.ivy.home=$HOME/.ivy2 -Dsbt.global.base=$OUT/sbt-global -Dsbt.boot.directory=$HOME/.sbt/boot -Dsbt.supershell=false -Dsbt.server.forcestart=false"
java -version > "$OUT/java-version.txt" 2>&1
cp /tmp/fsa-standard-clean-dependencies01.json "$OUT/dependencies.json"
git -C "$ROOT" rev-parse HEAD > "$OUT/source-commit.txt"
git -C "$ROOT" status --porcelain --ignore-submodules=all > "$OUT/source-status-before.txt"
test ! -s "$OUT/source-status-before.txt"
make -C "$ROOT/fpga" SUB_PROJECT=nm37 CONFIG=EmptyNM37Config GENERATOR_CLASSPATH="$OUT/generator.jar" "$OUT/generator.jar" > "$OUT/assembly.log" 2>&1
sha256sum "$OUT/generator.jar" > "$OUT/generator.sha256"
git -C "$ROOT" status --porcelain --ignore-submodules=all > "$OUT/source-status-after.txt"
test ! -s "$OUT/source-status-after.txt"
echo 'PASS: clean-source assembly; generated hardware comparison still required'
