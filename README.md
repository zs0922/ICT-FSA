# ICT-FSA：版本选择与统一构建流程

## 最新 attention 后端与测量分支（2026-12-15）

默认分支 `codex/ict-fsa-integration` 保留板卡与历史版本的总入口。最新标准 attention / MET1 源码在 **`codex/sa01-device-metrics`**，固定提交 **`5b6810bed1c54362e1ceab3e1577e937ed8018da`**。下方 original～A150 的通用构建命令用于原 FSA 路线；标准 attention 使用其专用复现步骤，不能混用旧 A150、IFETCH 和 SA01 镜像。

| 阶段 | 分支 | 固定提交 / 入口 | 已完成范围 |
|---|---|---|---|
| **当前 SA01 / MET1** | `codex/sa01-device-metrics` | [`5b6810bed1c54362e1ceab3e1577e937ed8018da`](https://github.com/zs0922/ICT-FSA/blob/5b6810bed1c54362e1ceab3e1577e937ed8018da/README.md) | DUT150/APB100；计数器版本完整布局布线、实验 bit 导出及224次attention板测；最新性能画像和研究诊断 |
| 研究边界与数据流分析 | `codex/fsa-research-scope` | [`a5fadd04cfaf90630437941c1ed93ff04a8ae9d0`](https://github.com/zs0922/ICT-FSA/tree/a5fadd04cfaf90630437941c1ed93ff04a8ae9d0/docs/research) | 上游、SA01与相关工作的贡献边界，时序/资源/算术强度分析；后续MET1板测见上一行 |
| 标准模型 native 提交 | `codex/a150-native-submit` | [`d986fc0a5aee9cff5181b58444674e862a83a497`](https://github.com/zs0922/ICT-FSA/blob/d986fc0a5aee9cff5181b58444674e862a83a497/docs/standard-attention/native-submit-results-20261126.md) | 同镜像Python/native提交对照；Llama性能与完整计时，FPGA混合后端仍慢于CPU |
| 标准 causal attention 与真实模型 | `codex/a150-standard-attention` | [`2f6a34e517a76fb33e579147c75e5d0051ed4b65`](https://github.com/zs0922/ICT-FSA/blob/2f6a34e517a76fb33e579147c75e5d0051ed4b65/docs/standard-attention/final-delivery-review.md) | 已测d16/64/128、因果位置/尾块；Qwen3、DeepSeek蒸馏及Llama Instruct真实FPGA模型链路 |
| 原FSA板端批量取指 | `codex/a150-inst-fetch` | [`a9f17468accdab1d441f1bbbd6d7425136b27af1`](https://github.com/zs0922/ICT-FSA/tree/a9f17468accdab1d441f1bbbd6d7425136b27af1/docs/inst-fetch) | 历史取指实现与导出阶段；后续同镜像板测结果已归档在[最新比较表](https://github.com/zs0922/ICT-FSA/blob/5b6810bed1c54362e1ceab3e1577e937ed8018da/docs/guide/evidence/legacy-ifetch-comparison.md) |
| 原FSA Python后端与非因果小模型 | `codex/a150-llm-backend` | [`8c53680fcdc6ce84dfa4237606dcdd5734c5d3da`](https://github.com/zs0922/ICT-FSA/tree/8c53680fcdc6ce84dfa4237606dcdd5734c5d3da/docs/llm) | 设备/MMIO复用、指令准备及缓存优化、限定d16非因果板测；不等同标准自回归模型 |

首次阅读可从[从零理解FSA与FSA+](https://github.com/zs0922/ICT-FSA/blob/5b6810bed1c54362e1ceab3e1577e937ed8018da/docs/guide/FSA-and-FSA-plus.zh-CN.md)开始，再看[最新MET1板测](https://github.com/zs0922/ICT-FSA/blob/5b6810bed1c54362e1ceab3e1577e937ed8018da/docs/research/met1-board-profile-20261203.md)及[研究问题与下一步实验](https://github.com/zs0922/ICT-FSA/blob/5b6810bed1c54362e1ceab3e1577e937ed8018da/docs/research/systolic-research-diagnosis-20261204.md)。

在新目录获取当前工作版本：

```bash
git clone --branch codex/sa01-device-metrics https://github.com/zs0922/ICT-FSA.git ICT-FSA-sa01
cd ICT-FSA-sa01
git checkout --detach 5b6810bed1c54362e1ceab3e1577e937ed8018da
```

随后阅读该checkout的README。构建、运行、导出工具及测试版本分别以对应验收记录为准；本次文档提交不表示重新构建或重测。PV feature交错目前只有独立RTL/单元综合结果，**尚未加入MET1镜像**；SA01批量descriptor、板端KV驻留及完整物理故障恢复尚未完成。旧结果与历史提交保留，不在已有构建目录切换版本。

---

**以original-nm37为例：选择版本 → 设置环境 → 恢复依赖 → 编译/验证/仿真 → 布局布线 → 导出bitstream。** U280、NP19A及NM37优化版本沿用这条流程，具体替换项见第2节。`original`（U55C）仍使用上游make入口，请单独按[original README](https://github.com/zs0922/ICT-FSA/blob/474e92dc018df7a7a818aa329db967ebb829108c/README.md)执行，不使用下方统一入口。

## 1. 版本与commit对照表

| 版本 | Git分支 | 应切换到的完整commit | 对应完整流程 |
|---|---|---|---|
| **original** | `original` | `474e92dc018df7a7a818aa329db967ebb829108c` | [README](https://github.com/zs0922/ICT-FSA/blob/474e92dc018df7a7a818aa329db967ebb829108c/README.md) |
| **original-nm37** | `original-nm37-civ` | `87cd26500fc88f7051771e3cb1670001375c6b1f` | [README](https://github.com/zs0922/ICT-FSA/blob/87cd26500fc88f7051771e3cb1670001375c6b1f/README.md) |
| **original-u280** | `original-u280` | `ab28e170feb2c29d347dd476f45fd29456cf0d7b` | [README](https://github.com/zs0922/ICT-FSA/blob/ab28e170feb2c29d347dd476f45fd29456cf0d7b/README.md) |
| **original-np19a** | `original-np19a` | `8407bdd8d4bd6d0aae56a1a549353f8c35f2124f` | [README](https://github.com/zs0922/ICT-FSA/blob/8407bdd8d4bd6d0aae56a1a549353f8c35f2124f/README.md) |
| **nm37-A70-P3** | `codex/nm37-a70-p3` | `8cc6b42536334892b88f6214f39d3afe5daa2504` | [README](https://github.com/zs0922/ICT-FSA/blob/8cc6b42536334892b88f6214f39d3afe5daa2504/README.md) |
| **nm37-A100** | `codex/a100-reproduction-fix` | `9b8911f4e9e5c6af49fe6b6287e9c88ee1031352` | [README](https://github.com/zs0922/ICT-FSA/blob/9b8911f4e9e5c6af49fe6b6287e9c88ee1031352/README.md) |
| **nm37-a110** | `codex/a110-reproduction-fix` | `7deb8e3e9416f2f3d25df9d45a5f65fc38302cda` | [README](https://github.com/zs0922/ICT-FSA/blob/7deb8e3e9416f2f3d25df9d45a5f65fc38302cda/README.md) |
| **nm37-a120** | `codex/nm37-a120-apb60` | `462a341eb250f74a3d0c7ca415ef765f693c1839` | [README](https://github.com/zs0922/ICT-FSA/blob/462a341eb250f74a3d0c7ca415ef765f693c1839/README.md) |
| **nm37-a150** | `codex/nm37-a150-apb100` | `1e07e6b09422435ce2914cbbb8a34bf793df708b` | [README](https://github.com/zs0922/ICT-FSA/blob/1e07e6b09422435ce2914cbbb8a34bf793df708b/README.md) |

- `original`是FSA/U55C原始基线；`original-nm37`的实际分支名为`original-nm37-civ`。
- A100/A110选择已独立复现的修复分支；原始迁移里程碑仍保留。A110/A120/A150分别为APB55/APB60/APB100。
- 默认分支只作为总入口，其硬件配置不是original-nm37；必须先切换。无需先构建其他版本。

## 2. 换版本时改哪些内容

| 选择的版本 | Vivado | RUN_VERIFY | SIM_SIZES | 生成bit文件名 |
|---|---|---:|---|---|
| original-nm37（本文示例） | 2020.2_AR75986 | 0 | `4` | NM37_EXPERIMENTAL.bit |
| original-u280 | 按该分支环境说明 | 0 | `4` | U280_EXPERIMENTAL.bit |
| original-np19a | 2024.2，安装VU19P支持 | 0 | `4` | NP19A_EXPERIMENTAL.bit |
| nm37-A70-P3 | 2020.2_AR75986 | 1 | `4 16` | A70-P3_EXPERIMENTAL.bit |
| nm37-A100 | 2020.2_AR75986 | 1 | `4 8 16` | A100_EXPERIMENTAL.bit |
| nm37-a110 | 2020.2_AR75986 | 1 | `4 8 16` | A110-APB55_EXPERIMENTAL.bit |
| nm37-a120 | 2020.2_AR75986 | 1 | `4 8 16` | A120-APB60_EXPERIMENTAL.bit |
| nm37-a150 | 2020.2_AR75986 | 1 | `4 8 16` | A150-APB100_EXPERIMENTAL.bit |

换版本时：修改下面的`VERSION`、`BRANCH`、`COMMIT`、`RUN_VERIFY`、`SIM_SIZES`，并选择对应Vivado安装路径。**频率、APB、板卡型号和PE流水由该commit的profile/源码决定，不手动设置频率环境变量。** 输出路径由VERSION自动区分。

每个版本使用独立源码目录，下载来源与缓存共用；当前deps不会自动重置已初始化到其他commit的子模块，所以不要在已构建目录原地切换。重新选择版本后从第3节开始，不覆盖旧输出。

## 3. original-nm37示例：下载和切换commit

```bash
export VERSION=original-nm37
export BRANCH=original-nm37-civ
export COMMIT=87cd26500fc88f7051771e3cb1670001375c6b1f
export RUN_VERIFY=0
export SIM_SIZES='4'
export WORK="$HOME/ict-fsa-$VERSION-attempt01"
mkdir "$WORK"
git clone --branch "$BRANCH" https://github.com/zs0922/ICT-FSA.git "$WORK/source"
export SRC="$WORK/source"
cd "$SRC"
git checkout --detach "$COMMIT"
git rev-parse HEAD | tee "$WORK/source-commit.txt"
cat profiles/current.json
export BUILD_OUT="$WORK/build-attempt01"
export EXPORT_OUT="$WORK/bits-attempt01"
```

例如改跑A100，只需先改为以下五个值，再执行上面从`export WORK=...`开始的命令，后续流程相同：

```bash
export VERSION=nm37-A100
export BRANCH=codex/a100-reproduction-fix
export COMMIT=9b8911f4e9e5c6af49fe6b6287e9c88ee1031352
export RUN_VERIFY=1
export SIM_SIZES='4 8 16'
```

如果WORK已存在，换attempt02。Bash/tmux中逐步执行，失败后停止检查，不要在交互终端设置`set -euo pipefail`。后面的循环会在失败时退出循环，不代表可以继续后续阶段。

## 4. 环境与依赖

按当前checkout的`docs/reproduction/environment.md`准备工具。下面安装路径必须替换成实际路径；NP19A将Vivado改为2024.2。首次缺少Spike/FESVR双库时按该环境文档的安装步骤补齐，无需先构建其他版本。

```bash
source /absolute/path/to/Vivado/2020.2/settings64.sh
export JAVA_HOME=/absolute/path/to/jdk-20.0.2
export RISCV=/absolute/path/to/spike-prefix
export CHISEL_FIRTOOL_PATH=/absolute/path/to/circt/bin
export PATH="$JAVA_HOME/bin:$CHISEL_FIRTOOL_PATH:/absolute/path/to/verilator/bin:$RISCV/bin:$PATH"
export CC=/usr/bin/gcc
export CXX=/usr/bin/g++
export LD_LIBRARY_PATH="$RISCV/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export FSA_JOBS=4
export MAKEFLAGS=-j4
unset JDK_JAVA_OPTIONS _JAVA_OPTIONS

# 所有版本可共享下载缓存；生成结果仍独立。
export ICT_CACHE="$HOME/.cache/ict-fsa-downloads"
export UV_CACHE_DIR="$ICT_CACHE/uv"
export COURSIER_CACHE="$ICT_CACHE/coursier/v1"
export SBT_OPTS="-Dsbt.ivy.home=$ICT_CACHE/sbt/ivy2 -Dsbt.boot.directory=$ICT_CACHE/sbt/boot -Dsbt.global.base=$WORK/sbt-global"
export JAVA_TOOL_OPTIONS="-Dsbt.supershell=false -Dsbt.server.forcestart=false -Dsbt.server.autostart=false $SBT_OPTS"
cd "$SRC"
```

源码依赖二选一，报告文件不要重复使用：

```bash
# 已有下载齐全的源码：推荐复用，不重新联网下载。
export DEPS_SOURCE=/absolute/path/to/existing-source
python3 scripts/fsa.py deps --local-source "$DEPS_SOURCE" --report "$WORK/dependencies.json"
```

```bash
# 首次没有可复用源码时，改用这一条。
python3 scripts/fsa.py deps --report "$WORK/dependencies.json"
```

本地来源必须包含目标版本的Git对象；脚本独立复制依赖并核对pin，不修改旧源码，也不依赖旧目录永久存在。节省网络下载但仍占独立磁盘空间。不要软链接共享依赖源码。

**优化版本先安装形式验证工具，再运行doctor/build。** A100/A110等在build准备阶段就记录Yosys，不能等到verify时才安装。original-nm37等无verify后端的基线跳过。

```bash
if [ "$RUN_VERIFY" = 1 ]; then
  python3 -m venv "$WORK/formal-env" && \
  "$WORK/formal-env/bin/pip" install -r "$SRC/scripts/ict/formal-requirements.txt" && \
  export YOSYS="$WORK/formal-env/bin/yowasp-yosys" && \
  "$YOSYS" -V
fi
```

安装或版本命令失败时先停止，不继续build。缺少ensurepip时安装系统python3-venv；无需sudo pip。新终端需要重新export YOSYS，或恢复完整环境。

随后检查工具并创建Python环境：

```bash
python3 scripts/fsa.py doctor
uv sync --frozen --python 3.13 --project "$SRC/generators/easyfloat"
uv sync --frozen --python 3.13 --project "$SRC/generators/fsa/python"
export FSA_PYTHON="$SRC/generators/fsa/python/.venv/bin/python"
"$FSA_PYTHON" -c 'import numpy, torch, pyeasyfloat; print("Python imports OK")'
```

doctor检查JDK20.0.2、firtool1.75、Verilator5.022、GCC/G++13.3和对应Vivado等；工具存在不代表构建通过。默认分支新版doctor对存在verify后端的profile检查`${YOSYS:-yowasp-yosys}`是否可执行及`-V`是否成功；无verify后端则不强制安装。它不替代形式证明，也不保证任意Yosys版本兼容，安装应使用仓库固定requirements。

**表中历史固定commit不会自动获得新版doctor。** 正在复现A100的用户不应在已有构建源码中pull/cherry-pick；执行上面的安装和`"$YOSYS" -V`即可。保持原commit及构建结果不变。

## 5. 编译、验证和仿真

每个阶段在同一输出目录只执行一次。`verify`可能显示verify-0.log、verify-1.log等多个子命令日志，最后`COMPLETE: verify`表示整阶段成功。再次调用得到`verify already has status=completed`是重复运行保护，不是验证失败；执行status确认后继续sim，不删除receipt、不为此重新build。若仅因缺工具导致build失败，补齐环境后选新的BUILD_OUT/EXPORT_OUT，保留原日志和下载缓存。

```bash
# Scala/Chisel生成器编译，不是FPGA综合。
python3 scripts/fsa.py build --out "$BUILD_OUT"
```

```bash
# original-nm37的RUN_VERIFY=0，自动跳过；优化版为1。
if [ "$RUN_VERIFY" = 1 ]; then
  python3 scripts/fsa.py verify --out "$BUILD_OUT"
fi
```

```bash
# 根据第2节设置的规模逐个执行，任一失败即停止循环。
for N in $SIM_SIZES; do
  python3 scripts/fsa.py sim --out "$BUILD_OUT" --array-size "$N" || break
done
python3 scripts/fsa.py status --out "$BUILD_OUT"
```

确认所有要求的阶段均完成后继续。**original-nm37到这里就完成固定仿真，直接进入第6节；不需要执行sim16或seq1024追加测试。**

| 参数 / 配置 | 控制什么 | original-nm37的取值 |
|---|---|---|
| `SIM_SIZES`、`sim --array-size` | Verilator仿真PE阵列 | `4`表示4×4 |
| `sim-extra --seq` | 输入序列长度 | 不改变PE阵列规模 |
| 板级`EmptyNM37Config` | elaborate/implement生成的真实硬件 | `Configs.fsa16x16.copy(nMemPorts = 1)`，16×16 |

仿真用`AXI4FSA4X4Fp16Config`，板级用`EmptyNM37Config`；后端分别选取配置。`SIM_SIZES`不是板级生成器参数，不会把bitstream变为4×4，也无需在elaborate前把它改成16。sim4通过只能证明对应小规模回归，不代表已经运行过16×16仿真。

可选：优化版已完成sim16后追加长序列验证。下面检查当前profile及声明的仿真规模，original-nm37会自动跳过：

```bash
if python3 -c 'import json; p=json.load(open("profiles/current.json")); raise SystemExit(0 if 16 in p["array_sizes"] else 1)' \
   && [[ " $SIM_SIZES " == *" 16 "* ]]; then
  timeout --signal=TERM --kill-after=10s 7200s \
    python3 scripts/fsa.py sim-extra --out "$BUILD_OUT" \
    --array-size 16 --seq 1024 --max-cycles 10000000 \
    --result-out "$WORK/sim-seq1024-attempt01"
else
  echo 'SKIP: 本次不执行16×16追加仿真，继续第6节。'
fi
```

若旧命令在original-nm37上报`Invalid array/sequence/max-cycles`，原因是profile只允许`array_sizes: [4]`而传入了16；该检查在启动仿真和绑定输出前执行，不破坏已经完成的sim4。无需删除结果、重新build或修改profile。

展开后可核对本次生成的两套配置（在elaborate完成后执行）：

```bash
python3 - "$BUILD_OUT" <<'PYCONFIG'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
for pattern in ('sim4/**/*.FSAConfig.json', 'NM37/fpga/**/*.FSAConfig.json'):
    for path in sorted(root.glob(pattern)):
        c = json.loads(path.read_text())
        print(path.relative_to(root), 'PE:', c['sa_rows'], 'x', c['sa_cols'])
PYCONFIG
```

original-nm37预期仿真配置输出4×4，NM37板级配置输出16×16。不要修改profile列表来绕过参数检查；如需新增16×16原始基线回归，应另行实现并验证。

## 6. 展开RTL、完整布局布线、导出bitstream

```bash
python3 scripts/fsa.py elaborate --out "$BUILD_OUT"
python3 scripts/fsa.py implement --out "$BUILD_OUT"
python3 scripts/fsa.py status --out "$BUILD_OUT"
```

implement执行综合、布局布线并保存时序/资源等报告，不自动导出bit。成功后：

```bash
python3 scripts/fsa.py export --out "$BUILD_OUT" --result-out "$EXPORT_OUT"
(cd "$EXPORT_OUT" && sha256sum -c SHA256SUMS)
cat "$EXPORT_OUT/experiment.json"
ls -lh "$EXPORT_OUT"/*.bit
```

original-nm37结果为`NM37_EXPERIMENTAL.bit`和配套`FSAConfig.json`；其他名称见第2节。export检查实际时序/DRC，不要求手写CDC审查JSON。A110等若仅CDC审查待完成，但实际routed产物已被记录，可按对应文档执行实验export；不能绕过真正的综合/布线/时序失败。

## 7. 烧录与attention：此处区分版本

**从源码到bit的入口基本相同，板测尚未完全统一。** original-nm37和original-u280当前没有已验收的统一attention入口，不能照抄优化NM37的test命令。其源码、sim4、完整实现及实验bit导出已有记录，实板仍待验证。

对提供program入口的版本，先在Hardware Manager确认实际JTAG目标/器件、PCI BDF及XDMA映射，再执行：

```bash
export HW_TARGET='实际完整JTAG target'
export HW_DEVICE='实际FPGA器件名'
export BDF='0000:18:00.0'  # 示例，按实际设备修改
export PROGRAM_OUT="$WORK/program-attempt01"
python3 scripts/fsa.py program --export "$EXPORT_OUT" \
  --hw-target "$HW_TARGET" --hw-device "$HW_DEVICE" --bdf "$BDF" \
  --out "$PROGRAM_OUT" --dry-run
python3 scripts/fsa.py program --export "$EXPORT_OUT" \
  --hw-target "$HW_TARGET" --hw-device "$HW_DEVICE" --bdf "$BDF" \
  --out "$PROGRAM_OUT"
```

这是SRAM烧录，不写flash。首次PCIe未枚举时先在Hardware Manager烧录，再保持板卡供电软重启，重新确认BDF并加载XDMA驱动。换环境变量不等于换FPGA镜像。

### NM37优化版（A70-P3至A150）

```bash
export DEVICE=xdma0  # 核对本机BDF映射
export RESULT="$WORK/board/seq16-attempt01"
sudo timeout --signal=TERM --kill-after=10s 600s \
  "$FSA_PYTHON" -u "$SRC/scripts/fsa.py" test --export "$EXPORT_OUT" \
  --receipt "$PROGRAM_OUT/program.json" --device "$DEVICE" --bdf "$BDF" \
  --seq 16 --repeat 5 --warmup 1 --out "$RESULT"
```

### NP19A

先核对实装DDR4与配置MTA16ATF2G64HZ-2G3一致。NP19A改用独立脚本：

```bash
export DEVICE=xdma0  # 核对本机BDF映射
export RESULT="$WORK/board/seq16-attempt01"
sudo timeout --signal=TERM --kill-after=10s 600s \
  "$FSA_PYTHON" -u "$SRC/scripts/np19a/attention.py" \
  --config "$EXPORT_OUT/FSAConfig.json" --bit "$EXPORT_OUT/NP19A_EXPERIMENTAL.bit" \
  --device "$DEVICE" --bdf "$BDF" --seq 16 --seed 0 --out "$RESULT"
```

两者都打印/保存Torch误差和PyEasyFloat比较。seq16通过后改`--seq 1024`、timeout7200s，并换新RESULT目录。sudo使用绝对Python路径，不必sudo -E。NP19A的bit路径不是实时硬件身份回读，必须保留真实烧录记录。

## 补充说明

- original/U55C使用独立[README](https://github.com/zs0922/ICT-FSA/blob/474e92dc018df7a7a818aa329db967ebb829108c/README.md)，不执行本文`scripts/fsa.py`流程；其中旧“未push”描述是历史状态，现在已发布。
- 当前实际证据：原始NM37/U280/NP19A已完成实现和实验bit导出，未实板验收；A70及A100/A110推荐提交完成独立回归和约束时序验证，CDC/板级验收仍有限制；A120/A150旧实验有实现证据，不等于迁入后所有提交均已完整重建。
- 完整历史分支、来源与缓存说明见[补充指南](docs/reproduction/all-versions.md)，NM37计数器与性能汇总见[详细流程](docs/reproduction/nm37-optimized-workflow.md)。
- 失败保留源码commit、依赖/工具记录、日志、配置、时序/资源/CDC报告、bit校验和、烧录记录和板测结果。用新attempt重试，不清空下载缓存、不复制旧JAR/RTL/DCP冒充重建、不补写成功标记。
- RelErr与PyEasyFloat逐位一致是不同指标；bubble不直接等于PE空闲率。不同版本的仿真内存接口及主机实现可能不同，不能把所有性能差异都归因于提频。
