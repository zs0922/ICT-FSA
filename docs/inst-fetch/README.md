# A150 板端指令取指实验

最新阶段状态：[DMA写完成、批量后端和物理实现记录](DMA_COMPLETION.md)。

分支 `codex/a150-inst-fetch` 从 `codex/a150-llm-backend` 的 `8c53680f` 创建。
这是**需要新RTL的实验**，不是现有A150 bitstream上的软件开关。保留原PE、算术流水、
150MHz DUT和100MHz APB目标。默认关闭，生成器增加 `-Dfsa.instructionFetch=true` 才启用。
不要拿旧A150 bitstream测试新寄存器，也不要用旧A150的审查/导出记录证明此实验通过。
不自动烧录；正式板测前仍须确认新bit身份及设备映射。

## 结构及边界

主机先把完整指令镜像上传HBM，等待上传完成，再写入起始地址、字数、模式和启动寄存器。
取指单元借用DMA端口0：原张量读ID=0，指令读ID=1；AR轮询仲裁后经两项队列寄存，
R按ID分流。其他DMA端口及写通道不变。NM37的这些端口经既有AXI互连访问同一个HBM。

首版最多一个未完成burst，每burst最多16拍、32拍接收FIFO；发AR前预留完整burst空间。
每拍拆成32位指令，低位先出，再进入既有rawInstQueue和Decoder。支持4KB边界拆分和
最后一拍的部分字；最后一拍仍须在主机镜像中补零，确保整个物理读范围可访问。
同一DUT时钟，无新CDC。单未完成burst和DMA公平仲裁是首版取舍，不承诺隐藏所有HBM延迟。

开始地址按总线拍字节数对齐，NM37为32字节；字数1..1,048,576。主机须检查镜像与
输入/输出不重叠且落在有效内存范围。硬件检查对齐、零/超长描述符、地址溢出、AXI响应和RLAST。
错误后停止输出并锁住会话；已执行的指令无法撤销，需诊断并复位整板后恢复，不能直接重投。
中途复位只有在整个AXI系统共同复位、旧事务已清除时才安全。

程序必须以停止fence结束。只有取指完成且raw FIFO只剩该fence时才允许其握手；
这避免提前停止后留下指令污染下一任务。非法的提前stop或缺少stop会超时，不静默接受。
矩阵/DMA最终完成仍由原fence规则控制，程序末尾应使用同时等待矩阵和DMA的stop fence。

## Attention程序的输出复用边界

快速取指不能直接套用旧attention指令流：其所有Q块复用同一个`O_t_tile`，
提交store后没有显式等待DMA消费完成。旧MMIO的供指空隙可能掩盖这个依赖缺口。
在本实验中，原调度的fetch seq256/1024数值失败；每块store后插入等待后，seq256/1024均通过。
详细结果见RESULTS.md。不能用原调度的低周期数作为正确性能结果。

本分支增加显式软件选项：

```python
scaled_dot_product_attention(q, k, v_transposed, br, bc,
                             serialize_output_store=True)
```

它在每块输出store后插入`fence(mx=True, dma=True, stop=False)`，再允许下一块计算。
`run.sh sim`在两种供指模式下均使用该选项；`verify_system.py`手动调用须传
`--serialize-output-store`。seq1024因此增加64条fence，指令字数由70,529变为70,593。
此为保守的正确性边界，后续可研究输出双缓冲或更精确的完成依赖以降低等待。
PE和算术流水不变。旧后端默认行为保留，尚未接入新的硬件取指寄存器。

## 寄存器（相对FSA控制基址）

旧0x00..0x30含义不变。启用功能后新增：

|偏移|读写|含义|
|---|---|---|
|0x34|RW|bit0：下一任务取指模式，0为旧MMIO|
|0x38/0x3c|RW|指令地址低/高32位|
|0x40|RW|有效32位字数，不包含补齐|
|0x44|R|bit0 busy，bit1 fetched/emitted done，bit2 error；不是计算完成|
|0x48|R|送入raw FIFO的字数|
|0x4c|R|取指运行时，下游ready但取指无字的周期数|
|0x50|R|能力标记0x49463031（IF01），不是bit构建身份|
|0x54|R|首条矩阵发射后raw FIFO为空的周期数|
|0x58|R|矩阵入口ready、有矩阵指令但信号量未满足的周期数|
|0x5c|R|DMA Decoder输出valid而下游不ready的周期数|

0x04启动时锁存模式和描述符；运行中不要改配置或混用0x00。取指模式下0x00背压，
并非第二路可并行提交。0x08=2才是计算完成；0x44的done仅表示字已送出。
这些诊断计数器可能重叠，不能相加后当作总bubble。新任务仍应先确认旧任务done且无错误。

## 从源码验证

先初始化本commit的锁定依赖。可读本地已有仓库复制，旧仓库不修改：

```bash
export SRC=/独立工作区/source
python3 "$SRC/scripts/ict_deps.py" --root "$SRC" \
  --local-source /已有完整源码 --report /独立工作区/dependencies.json
```

按主README准备Java20、firtool1.75、Verilator5.022、RISCV仿真库及Python环境。
只共享下载缓存；本实验不用旧生成器JAR或DCP作为最终验收产物。
不要在交互shell启用set -e。下面每步返回成功后再继续：

```bash
cd "$SRC"
export IFETCH_OUT=/独立工作区/build-attempt01
export RISCV=/已安装的riscv
export FSA_PYTHON="$SRC/generators/fsa/python/.venv/bin/python"
export SBT_OPTS="-Dsbt.ivy.home=$HOME/.ivy2 -Dsbt.global.base=$HOME/.sbt -Dsbt.boot.directory=$HOME/.sbt/boot -Dsbt.supershell=false -Dsbt.server.autostart=false"
export JAVA_TOOL_OPTIONS='-Xmx16G -Xss8M -XX:ActiveProcessorCount=16'

# 完整编译新生成器，不使用旧baseline的不可变校验入口。
bash scripts/inst-fetch/run.sh build

# 给出下载缓存中的Scala编译器和Chisel编译器插件路径。
export SCALAC_JAR=/缓存/org/scala-lang/scala-compiler/2.13.16/scala-compiler-2.13.16.jar
export CHISEL_PLUGIN_JAR=/缓存/org/chipsalliance/chisel-plugin_2.13.16/6.7.0/chisel-plugin_2.13.16-6.7.0.jar
bash scripts/inst-fetch/run.sh tracker
bash scripts/inst-fetch/run.sh unit

# 同一新RTL先跑旧MMIO，再跑HBM式取指；逐位比较PyEasyFloat。
bash scripts/inst-fetch/run.sh sim 4
bash scripts/inst-fetch/run.sh sim 16

# 新板级RTL及IP脚本；此步不是布局布线或时序通过。
bash scripts/inst-fetch/run.sh elaborate
```

系统仿真使用共享内存的 `FSA4X4Fp16Config/FSA16X16Fp16Config`。当前用
`FSA_SIM_FETCH_PRELOAD=1` 将指令与张量一起写入仿真 ELF，由 `+loadmem` 初始化，
TSI只写描述符并启动。保留区为0x8f000000；验证脚本检查其与输入不重叠。
这验证内存→AXI取指→Decoder→计算，不验证主机上传。不能用这些仿真周期推断板上端到端加速。

独立的TSI上传实验在第一笔内存写等待ACK时超时，尚未闭环，见RESULTS.md。
没有通过伪造写完成绕过该问题。板上将使用XDMA上传，与TSI测试路径不同，但也必须单独验证。
仿真地址不是板级地址，不可直接用于HBM板测。

长序列验收不能省略：早期seq≤64通过，但seq256/1024暴露了输出缓冲复用问题。
完成sim16后，在同一二进制上运行两种模式（同样启用输出等待）：

```bash
NAME=chipyard.harness.TestHarness.FSA16X16Fp16Config
for MODE in 0 1; do
  RESULT="$IFETCH_OUT/sim16/mode${MODE}-seq1024"
  mkdir "$RESULT" || break
  FSA_SIM_FETCH="$MODE" FSA_SIM_FETCH_PRELOAD=1 \
    PYTHONPATH="$SRC/generators/easyfloat" "$FSA_PYTHON" \
    scripts/inst-fetch/verify_system.py \
    --binary "$IFETCH_OUT/sim16/simulator" \
    --config "$IFETCH_OUT/sim16/generated-src/$NAME/$NAME.FSAConfig.json" \
    --seq 1024 --max-cycles 10000000 --serialize-output-store --out "$RESULT" \
    > "$RESULT/test.log" 2>&1 || break
done
python3 scripts/inst-fetch/summarize_sim.py --require-long --build "$IFETCH_OUT" \
  --out "$IFETCH_OUT/sim-comparison.md"
```

检查每个result.json的`bitwise_equal=true`和test.log中的执行计数。
仿真器的`*** PASSED ***`只说明执行结束，必须等Python数值比较也通过。

run.sh保留每阶段日志、拒绝覆盖已存在的阶段目录。build失败应换新输出目录，保留日志，
源码中的sbt增量编译缓存及下载缓存可以复用。unit结果包含生成器SHA256，不能用早期
原型覆盖旧JAR生成的单元测试代替完整源码编译后的验证。

## 验收范围

布局布线、150MHz整板时序、bitstream导出及真实板测必须单独完成；功能仿真不能证明提速。
已新增实验后端，真实板测仍需验证：核对能力标记、显式保留指令区、同步上传和描述符提交、
检查error/emitted与最终计算done，并保存包含上传的端到端时间。当前固定旧bit哈希的
FsaBackend刻意不接受新实验bit，不能跳过其身份校验来冒充旧A150结果。

当前实际验证进度、产物路径和限制见 [RESULTS.md](RESULTS.md)，
仿真对照表见 [SIMULATION.md](SIMULATION.md)。

构建入口关闭sbt assembly的旧输出路径缓存；仍复用Scala增量编译和下载缓存。
成功前检查JAR非空、必要类/资源及ZIP CRC，避免新目录被touch出空JAR。

## 为什么先做取指，而不是继续加深PE流水

上一阶段缓存指令计划、快速编码和原生MMIO循环已减少主机开销，但仍逐字向BAR写入。
本实验把这条路径换成“批量上传+硬件读取”。seq1024约70,529字，即282,116字节；
256bit总线至少需要8,817个有效数据拍。这个数量只说明传输量，不能直接换算真实任务时间：
还存在上传、读延迟、仲裁、FIFO背压及计算依赖。

验收必须同时对比指令准备、镜像上传、控制提交、等待完成、结果回读和整个attention调用。
预加载仿真不含上传，不能与旧板测18ms执行窗口或CPU端到端时间直接计算加速比。
同一新bit需要保留MMIO和fetch两种模式做配对测试，使用相同输入和重复次数。

## AXI写完成修复及实验后端（2026-11-19）

新版StoreQueue等待每个AXI B响应后才完成DMA请求；accRAM读取使用独立计数，
包括零repeat分片与指针回绕测试。PE流水不变。`FetchBackend`强制
`serialize_output_store=True`，与旧后端的plan key隔离；暂不移除输出store fence。

新增验证命令（与上述同一个新生成器配套）：

```bash
bash scripts/inst-fetch/run.sh store
# 新版sim阶段每个短case连续激活三次，不进行硬件复位。
bash scripts/inst-fetch/run.sh sim 16
# seq1024配对回归使用上文命令，FSA_SIM_TASKS默认1。
```

短/长数值回归全部通过并完成elaborate后，独立执行布局布线：

```bash
python3 scripts/inst-fetch/implement.py --build "$IFETCH_OUT" \
  --vivado /opt/Xilinx_2020.2/Vivado/2020.2/bin/vivado
```

输出位于`$IFETCH_OUT/board/.../obj`及`implementation/`。沿用A150的
150MHz DUT/100MHz APB约束、复位复制和报告脚本；不复用旧DCP，不修改旧构建。
此命令不生成/烧录bit；STA通过也不代表新增设计的CDC与板测已经验收。

**新后端仅用于将来通过验证的取指实验bit，不能直接运行于旧A150。**
`fsa.fetch_backend.FetchBackend`复用持久设备资源和plan cache，在板端内存最后
4MiB预留指令区。每次先检查tensor范围，再同步上传张量、上传32字节补齐指令、
读回descriptor并启动；完成时检查fetch error/emitted/rawInst并读回输出。
正常路径不落盘。发生短DMA、硬件fetch错误、超时等，session被标为不可继续使用。
Python deadline不能中断内核中阻塞的XDMA调用，外层仍需进程timeout。

导出manifest须为`profile=A150-APB100-IFETCH`，包含
`instruction_fetch=true, store_completion="axi-b-v1"`和真实bit/config哈希；
不得手改旧A150的manifest冒充新bit。IF01是能力寄存器，不是构建ID。
真正导出并由操作者烧录确认后，使用如下**板测模板**（当前尚无验收后的新bit）：

```bash
timeout --signal=TERM --kill-after=10s 7200s \
  "$FSA_PYTHON" scripts/inst-fetch/benchmark_board.py \
  --export "$FETCH_EXPORT" --device xdma0 --bdf 0000:18:00.0 \
  --loaded-bit-sha256 "$ACTUALLY_PROGRAMMED_BIT_SHA256" \
  --seq 16 64 128 256 512 1024 --repeat 3 --out "$NEW_RESULT"
```

记录分别列出plan准备、张量上传、指令打包校验/上传、descriptor提交、完成等待、
输出DMA以及整次backend耗时。PyEasyFloat在FPGA计时之外做逐位比较；不隐藏软件回退。
Mock transport测试只验证主机顺序与失败处理，不能替代真实XDMA上传验证。

同一新bit的公平配对：先以`--submission mmio --native-library /已有libfsa_queue.so`
运行并保存独立目录，再以`--submission fetch`运行另一目录，使用相同seq/repeat。
两种模式均使用安全输出store fence与相同指令，指令上传耗时只在fetch模式出现。
不指定native库时MMIO使用Python提交，报告中明确标记，不能冒充此前native基线。
