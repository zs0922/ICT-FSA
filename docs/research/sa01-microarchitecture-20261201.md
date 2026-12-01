# SA01：执行时序、资源、空泡和算术强度

日期：2026-12-01。本记录继续完善[研究边界](attention-boundary-20261201.md)，不修改硬件、不重新烧录。**SA01是先把标准attention语义逐阶段验证做通的实现；没有证据证明原FSA的融合阵列路线原则上做不了这些功能。当前SA01确实牺牲了部分融合、阵列复用和并发。**

## 1. 固定对象与证据等级

硬件源码 `fa8d586c533398c2ed31a66bf5ef022d1d6d5975`，bit SHA256 `91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43`，DCP SHA256 `7c303b82798302ff4f35935b0d7947baea125e01f87c164bed4bca69ea3bcff0`。DUT150MHz、HBM APB100MHz。与旧A150/IFETCH的d16非因果路径分开；旧bubble计数器及4.7%结果不能沿用。

| 证据 | 本文使用方式 | 不能推出什么 |
|---|---|---|
| 当前bit关联的routed利用率、STA报告 | 实际资源与150MHz时序通过 | 执行效率、算术Fmax、板级bubble |
| 当前RTL状态机/数据布局 | 推导周期、依赖、载荷与有效通道比例 | 精确设备总时间、实测内存带宽 |
| 已有带stall的功能仿真 | 验证该路径确实执行及数值正确性 | 将整个fixture周期除以tile数当稳态吞吐 |
| 已有native板测 | 主机阶段均值与模型请求性能 | 把wait视作纯硬件时间 |

来源：[导出元数据](../standard-attention/evidence/pv-bank-swap-bitstream-export/experiment.json)、[最终验收](../standard-attention/final-delivery-review.md)。资源/RTL哈希及计算结果见[分析JSON](figures/sa01-analysis.json)。导出时的`board_tested=false`是当时快照；后续模型板测在独立记录中，不回写旧导出证据。

## 2. 数据通路与硬件单元

![当前SA01数据流](figures/sa01-dataflow.png)

原FSA主要在同一阵列复用QK、EXP和PV；仍有边缘CMP、外部Accumulator/accRAM和reciprocal配合，不是全部运算只靠256个PE。当前SA01从CMP之前截取FP32 score，禁用原CMP/accumulator控制，再进入独立后处理。综合报告中没有活跃CMP层级，不能仅依据generic Scala的声明加上16个CMP。

以下模块归因来自**同一候选的综合层级**，不是布局布线后的模块面积：

| 模块 | 有效硬件单元 | LUT | FF | DSP | RAMB36 |
|---|---|---:|---:|---:|---:|
| QK mesh | 256 PE，FP16乘法/FP32累加 | 200,258 | 49,792 | 256 | 0 |
| 跨维度片合并 | 16 FP32加法器，以FMA实现 | 15,616 | 4,288 | 32 | 0 |
| score finalize | 16 scale通道，附mask/max/状态 | 18,015 | 4,530 | 32 | 0 |
| online softmax | 16组；每组delta、log2(e)转换、EXP2、denominator更新 | 72,676 | 22,887 | 128 | 0 |
| PV | 16 FP32 FMA，feature/key顺序复用 | 24,415 | 10,546 | 32 | 0 |
| normalize | 1共享reciprocal、16乘法通道 | 14,905 | 5,337 | 34 | 0 |
| QK scratchpad | 512×16×16bit逻辑容量=16KiB | 256 | 2 | 0 | 8 |
| `standard`整个子树 | 上述部件及控制/缓冲等；不是上面几行简单求和 | 356,860 | 104,274 | 514 | 8 |
| 整板综合 | 包含PCIe/HBM shell | 384,711 | 134,995 | 514 | 60 |

DSP完整对账：`256+32+32+128+32+34=514`。不同算术单元精度、用途和发射间隔不同，不能说成514个等价FMA/cycle，也不能直接求和当attention峰值。

最终**整板布局布线**资源为：

| 资源 | 已用 | 器件容量 | 占比 |
|---|---:|---:|---:|
| LUT | 380,924 | 1,303,680 | 29.22% |
| FF | 133,849 | 2,607,360 | 5.13% |
| DSP48E2 | 514 | 9,024 | 5.70% |
| RAMB36 | 60 | 2,016 | 2.98% |
| URAM | 0 | 960 | 0% |
| CLB sites | 65,970 | 162,960 | 40.48% |

整板数值不能叫“FSA核独占资源”。SLR0/1的CLB站点占用分别60.04%/57.53%，全器件平均低不等于局部宽松。实例化HBM接口数也不等于SA01利用的并行通道数或带宽。

PV两组128×512bit的history/work bank共16KiB，另有1KiB weights；这是提交前后状态的角色交换，**不是两个可并行执行的tile上下文**。这些存储由当前综合映射到LUTRAM等资源，并非全部BRAM。

资源来源：[综合层级](../standard-attention/evidence/pv-bank-swap-routed-timing/post_synth_utilization.txt.gz)、[最终利用率](../standard-attention/evidence/pv-bank-swap-bitstream-export/utilization.txt.gz)。结构来源：[GenerateControllerScore](../../prototypes/standard_attention/GenerateControllerScore.scala#L31)、[online算术](../../prototypes/standard_attention/GenerateOnlineSoftmax.scala#L14)、[归一化算术](../../prototypes/standard_attention/GenerateNormalize.scala#L12)。

## 3. 执行时序：哪些并行、哪些串行

![SA01执行时序](figures/sa01-schedule.png)

图A是顺序/重叠关系，横向宽度没有周期比例；图B/C才使用明确推导的时钟周期。不能把图A当示波器或仿真trace。

1. 主机逐tile上传QK和V，写descriptor/START，然后wait/ACK；末KV tile读回O。
2. 硬件先把该tile的全部QK读入scratchpad，再按d/16片执行LOAD、DOT和FP32片间累加。
3. **V读取与QK/score/softmax可重叠**，到达后保存在独立缓冲；不能把所有访存都画成串行。
4. 完整score经过scale/mask/max；softmax收齐16个key beat才开始在线统计计算；PV收齐16个weight beat才开始算术。
5. PV每次接收一个feature对应的16个V值，16路FMA对应query，依次处理16个key。全feature完成后发布结果并交换history/work bank。
6. 只有末KV tile做reciprocal、归一化和写回。它在PV开始发布后才启动；归一化对PV发布施加背压。非末tile不写回O。
7. 单描述符/单活动tile限制下一tile提前进入。QK在后续softmax/PV/normalize阶段没有新tile可做。同tile发送与下游接收可以重叠，但这不等于跨tile流水。

源码：[autonomous scheduler](../../prototypes/standard_attention/autonomous_attention.sv#L95)、[V预取](../../prototypes/standard_attention/memory_controller_attention.sv#L75)、[阶段启停](../../prototypes/standard_attention/controller_attention.sv#L75)、[主机循环](../../examples/standard_attention/backend.py#L151)。

### 可以严格推导的周期

以下是假设输入可用、输出无背压的内部阶段占用；begin/end还有少量握手边沿，不把发送和接收重复相加。`d`为Q/K维度，`d_v`为V/O维度，二者均支持16/64/128，表中只为便于比较取相等。

| 工作 | 周期公式 | d=d_v=16 | 64 | 128 |
|---|---|---:|---:|---:|
| 维度片数 | d/16，非周期 | 1 | 4 | 8 |
| score scale输入/算术 | 16×5 | 80 | 80 | 80 |
| score发布 | 16×2 | 32 | 32 | 32 |
| softmax算术 | (1 INIT +16 key)×14 | 238 | 238 | 238 |
| PV算术 | d_v×(1 SCALE +16 ACCUM)×5 | 1,360 | 5,440 | 10,880 |
| PV接收V | d_v | 16 | 64 | 128 |
| PV无背压发布 | 2d_v | 32 | 128 | 256 |
| 末tile归一化产品 | 5d_v | 80 | 320 | 640 |

PV本地非末tile三项小计`88d_v`，还不含16拍weights接收和begin握手。末tile不能把`2d_v`与`5d_v`简单独立相加，因为发布/接收握手重叠且受背压。

PV每个依赖操作：phase0锁存操作数，phase1/2等反馈，phase3锁存结果，phase4校验/提交。即使fresh使SCALE输入为零、mask使某些乘积为零，也仍走SCALE和16轮ACCUM。此处II=5是**当前调度依赖间隔**，不是FMA不能接受独立输入的物理限制。

softmax每轮0…13共14拍，顺序完成差值、log2(e)转换、EXP、denominator更新。硬件有多个独立算术模块，但控制器没有在不同key/context之间交错发射。

归一化共享reciprocal：FP32有19个依赖FMA操作，每个占3拍，因此有效query每行57拍；无效行跳过占1拍。`r`个有效query的准备为`57r+(16−r)`：r16是912拍，r1是72拍。只在末KV tile支付，不能给每tile都加912拍。

QK波前可由既有逐拍测试定位：DOT命令接受后首/末aligned向量为+51/+66拍，**不含前面的LOAD、HBM读取、片间合并**。完整d64/d128总时间受capture信用和FP32返回握手影响，不能仅将66×片数当总周期。测试依据：[test_controller_score](../../prototypes/standard_attention/test_controller_score.cpp#L139)。

算术证据：[scale状态机](../../prototypes/standard_attention/score_finalize.sv#L102)、[softmax阶段](../../prototypes/standard_attention/online_softmax.sv#L21)、[PV阶段](../../prototypes/standard_attention/pv_accumulate.sv#L105)、[normalize](../../prototypes/standard_attention/normalize.sv#L90)、[Reciprocal.nCycles](../../generators/easyfloat/src/main/scala/easyfloat/Reciprocal.scala#L132)。当前集成宏由[package_attention.py](../../prototypes/standard_attention/package_attention.py)固定，不能套用早期无内部寄存器的prototype周期。

## 4. 空泡分析必须分四种口径

| 类别 | 当前可以确认的原因 | 能否给出实际比例 |
|---|---|---|
| 主机供给间隔 | 打包、上传、逐tile控制和完成确认；无下一descriptor在途 | 已有主机分段时间；没有设备空闲周期计数 |
| 阶段不重叠 | 单活动tile，QK不能趁PV计算下一个tile | 结构可确认；精确比例需阶段时间戳 |
| 依赖发射间隔 | PV每5拍、softmax每14拍才进入下一个依赖操作 | 可推导调度占用；不是FIFO空或逻辑不翻转比例 |
| 无效通道/运算 | decode单query补齐16条query lane；tail/causal对角mask | decode query有效占用1/16=6.25%；不是整板bubble率 |

在PV算术阶段，以“16路每拍各一条独立FMA”为比较基准：依赖操作发射率为1/5=20%；单query考虑通道占用后为`1/5×1/16=1.25%`。这包含SCALE及可能为零的操作，不代表全部是语义必要工作，更不是端到端PE利用率；其余周期可能在处理反馈或重复保持的操作数，不能称为电路全空闲，也不能宣称实现交错即可无成本达到100%。

只计PV矩阵乘、FMA=2 FLOP、150MHz，并扣除SCALE占用：

`PV有效速率 ≤ 2×q×16×d_v / (85d_v) ×150MHz`

完整q16约0.904 GFLOP/s，decode q1约0.0565 GFLOP/s；仍仅为PV算术窗口上界，加入V接收、发布、其他阶段/主机会更低。不要与不同精度的原256PE峰值直接当公平加速比。

既有长上下文仿真包含128个KV tile、两个causal d128任务、1,815,701 fixture cycles，但还包含内存/控制背压。它不是1024 query完整prefill，也不是板测cycle。见[long-context日志](../standard-attention/evidence/pv-bank-swap-long-context/test.log.gz)。

目前不能给出可信的“SA01实际bubble=某百分比”。应增加或仿真记录descriptor accept/done、QK fetch/wave、softmax、PV、normalize、writeback时间戳；每单元分别统计无任务、数据不可用、反馈依赖、输出背压、有效运算，保持分类互斥。掩码/有效lane另计，不能混入同一个总cycle分母。本阶段没有修改RTL去添加这些计数器。

## 5. 算术强度：每传输一字节做多少有效计算

先明确边界，避免只有一个含糊的“AI”。本文计算当前布局下**有效QK+PV FLOP / 主机DMA数据载荷字节**，FMA按2 FLOP，排除softmax、rescale、归一化；排除MMIO、TLP包头、ECC、refresh和内存内部访问。后几项会增加实际代价，因此不是实测链路效率。

一个16×16物理tile：Q/K各16×d×2byte，合计`64d`；V是16×d_v×4byte=`64d_v`。每个Q tile只有末KV tile读回O，固定16×d_v×4byte=`64d_v`，decode也先读全16行再裁切。Q和共享KV会随tile/head重复上传。

设有A个语义有效query-key pair、J个KV tile任务、Tq个Q tile：

`F = 2A(d+d_v)`；`B = J×64(d+d_v) + Tq×64d_v`；`AI_host_payload = F/B`。

若统计HBM共享接口上的**输入上传写+核读取、核输出写+主机下载读**四类载荷，总载荷为`2B`，相应强度为`F/(2B)`。这是当前内存往返的载荷模型，不是HBM理论带宽；不能与只统计kernel读写的roofline混用。MMIO读回/协议开销另算。

以下固定单head、d=d_v=64，causal prefill启用当前prefix tile跳过：

| 场景 | 任务数 | 有效QK/PV FLOP | 上传/下载载荷byte | AI_host | AI_HBM四类载荷 |
|---|---:|---:|---:|---:|---:|
| 完整16 query×16 key | 1 | 65,536 | 8,192 / 4,096 | 5.333 | 2.667 |
| 16 query×1024 key，全部有效 | 64 | 4,194,304 | 524,288 / 4,096 | 7.938 | 3.969 |
| decode 1 query×1024 key | 64 | 262,144 | 524,288 / 4,096 | 0.496 | 0.248 |
| causal prefill 1024×1024 | 2,080 | 134,348,800 | 17,039,360 / 262,144 | 7.765 | 3.883 |

decode与16 query场景传同样字节但有效计算少16倍；这说明当前补齐、重复上传和映射代价，不是decode算法必然浪费16倍。仅去掉补齐仍受每token扫描KV的算法特性约束；若板端KV驻留，PCIe强度和HBM强度还会分离。GQA合并可复用同组KV，跨不同KV组则要提供不同K/V和独立状态。

causal对角块仍执行部分mask掉的槽位；prefix只跳过完整未来块。表中的有效FLOP按`1024×1025/2`个pair算，不能把完整方阵FLOP用来美化吞吐。实际算术槽位、算法必要FLOP、全部硬件指令操作数应分别记录。

![算术强度与已有主机测量](figures/sa01-intensity-host.png)

右图是已有Llama128入/128出native样本，10次正式请求均值420.87s；其中wait162.52s。当前没有设备阶段计数，**不能由这162.52s画出真实设备周期占比**。也不能只用QK阵列名义峰值和HBM峰值画一条roofline解释整个串行多单元系统；需要按阶段吞吐、实际字节与并发关系建立约束。

## 6. 静态时序与执行时序是两回事

![实际STA路径延迟](figures/sa01-static-timing.png)

| 报告检查 | 实际路径 | Slack | 数据路径 |
|---|---|---:|---|
| 整板最差Recovery | APB100 deglitch reset → DUT150 reset catcher CLR | +0.012ns | 3.670ns：logic0.078 / route3.592 |
| DUT最差Setup | wrangler reset同步链 → mesh_9_7的u_output_valid寄存器D | +0.040ns | 6.367ns：logic0.201 / route6.166 |

整板WHS+0.010ns，setup/hold/pulse失败端点均0。整板最差路径的requirement为3.333ns，时钟偏斜/uncertainty等仍参与Slack，不能简单要求data delay小于表面周期。DUT路径为1级LUT，96.843%延迟来自布线。说明当前报告最差的是复位/控制分发，不是“FMA有多少拍”或“bubble有多少”。不能据此宣称算术Fmax=150MHz，或用Recovery的0.012ns直接反推最高频率。

完整路径名：

```text
wrangler/deglitched_deglitch/reg_0_reg/C
→ wrangler/nodeOut_reset_catcher/io_sync_reset_chain/output_chain/sync_0_reg_rep_replica_6/CLR

wrangler/nodeOut_reset_catcher/io_sync_reset_chain/output_chain/sync_0_reg_rep__0/C
→ dutDomain/standard/core/core/datapath/core/compute/compute/compute/scores/scores/capture/parts/mesh/mesh_9_7/io_u_output_valid_REG_reg/D
```

来源：[timing summary](../standard-attention/evidence/pv-bank-swap-routed-timing/timing.txt.gz)、[global maximum top100](../standard-attention/evidence/pv-bank-swap-routed-timing/global_max_top100.txt.gz)。这些是已完成的物理实现报告，本阶段没有新跑Vivado。

## 7. 为什么改数据流，原融合阵列究竟有什么问题

原FSA路径大致是`Q驻留PE → K上行QK → CMP更新max → score回驻PE → 减max/scale/EXP → P驻留PE → V下行PV → Accumulator/accRAM更新 → reciprocal/归一化`。这种融合能复用256PE、减少P搬运，并让波前操作重叠；不应将当前SA01的低效率倒推为原方法错误。论文机制见[FSA §3–4](https://arxiv.org/html/2507.11331v4#S3)，代码见[ExecutionPlan](../../generators/fsa/src/main/scala/fsa/ExecutionPlan.scala#L251)和[Accumulator](../../generators/fsa/src/main/scala/fsa/Accumulator.scala#L47)。

迁移到当前标准目标时，冻结实现有以下具体障碍：

| 原接口/实现 | 直接沿用的问题 | 保留融合需要补什么 |
|---|---|---|
| `bc=d`、常用入口d=阵列行数 | 16PE高阵列不能直接以原指令处理d64/128 | 区分物理N、逻辑d、Br/Bc、d_v，扩展ISA/调度 |
| QK底部seed为0，score随后进入CMP/EXP | 不能把4/8次独立attention的结果相加 | 完整FP32跨片累加后再FINALIZE；softmax不能先做再求和 |
| CMP回流和PE resident是FP16 | 用原resident保存partial会每片降精度；当前SA01的P/V却是FP32 | 独立FP32 partial bank/seed端口，或扩位/明确量化合同 |
| scale绑定物理rows | d64继续用d16的scale会错 | scale依据逻辑head_dim，主score和alpha一起校正 |
| 固定波前时序 | 背压、不同维度循环可能使数据/控制错位 | 结果capture预留、真实retirement、上下文身份和状态寿命 |
| P驻留后执行PV，输出维度固定 | 多V片时可能错误重复更新alpha/l，或覆盖P/输出历史 | 保持P跨V片复用，O分bank，每KV tile恰当重缩放 |
| 历史本地mask接口不完整 | 零padding不等于mask，decode需绝对位置 | tail/offset/empty row语义及valid传播；不是必须拆后处理 |

数学上关键顺序是：`S = Σ_s Q_s K_s^T`，然后对完整S做scale/mask/max/exp；`softmax(Σ_s S_s)`通常不等于各片softmax的和。原代码没有自动提供此完整d循环，不代表脉动阵列做不到。

**causal本身不是分离的理由**：[上游固定版本](https://github.com/VCA-EPFL/FSA/tree/3d2c70b6c365deddc099bee72c72150895a3da45)已在原融合结构上加入causalCounter。任意offset/tail能力仍需分别验证。原FP16驻留P与FP16流入V，和SA01 FP32 P/V不是同一数值合同：若恢复融合并降到FP16，必须重新报告误差/模型结果，不能宣称bitwise等价。

历史提交支持的工程解释：`54bdba18`先定义分片/语义，随后真实PE capture和FP32 partial bank；`376f5422`独立验证PV/normalize；`db992186`连接完整query-block；`ecd20e18`接入NM37。分阶段降低了验证复杂度，但逐步串起来的正确性实现不等于最优架构。没有做过同资源、同精度的融合/分离A/B，不能宣称拆分更好或原方案不能用。

## 8. 收敛后的研究边界

当前缺点应归到四层：shape/数值合同泛化、原融合链未扩展而被旁路、独立单元没有跨tile并发、主机/内存重复提交。它们不全部是FSA论文的缺陷。

下一步比较至少三种同合同路线：

1. **常规改进的分离路径**：KV驻留/批量控制、PV独立feature交错、合理GQA分组；feature交错需要额外操作数/状态缓冲和端口。先证明收益不依赖修补弱基线。
2. **扩展原融合路径**：FP32跨维片状态、完整score后finalize、P跨V片驻留及可变shape调度；保留/改变精度分别评估。
3. **少量共享边缘单元的折中**：选择PV/softmax/状态的复用与并发，按总DSP/LUT/存储端口/带宽比较，不只固定PE数。

需要验证的矛盾是：提高query通道占用是否破坏共享KV，扩大状态驻留是否增加端口/路由和反馈延迟，是否仍能在等资源下胜过常规静态方法。当前结构分析指出了问题，尚未证明新机制或创新空白。

## 9. 复现本次图表

在本仓库根目录，使用带matplotlib的Python和Droid Sans Fallback或Noto Sans CJK字体：

```bash
python3 docs/research/analyze_sa01.py
```

脚本只读归档报告，产生本目录figures下4组PNG/SVG、[AI CSV](figures/sa01-arithmetic-intensity.csv)、[JSON与来源哈希](figures/sa01-analysis.json)。不启动Vivado、仿真或板测。RTL周期是手工审计后编码的公式，不是脚本自动解析状态机所得；公式边界和源码行已在上文列出。

本次验收：图表实际渲染检查、资源解析与514DSP求和、AI公式特例/causal任务数/16倍关系校验、来源哈希与链接核对。后续改变调度或精度，必须重新审计公式，不能原样沿用图表。
