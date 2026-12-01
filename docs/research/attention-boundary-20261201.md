# FSA 后续研究边界与贡献对照

日期：2026-12-01。结论基于固定源码、已有板测及六篇论文全文的相关章节。**当前工作形成了标准attention实验平台；尚未形成经对照证明的新架构贡献。** 下一步研究对象应是语义泛化后的小阵列效率，而不是把迁移、提频和接口修复合并称为创新。

后续补充：[当前SA01时序、资源、空泡与算术强度](sa01-microarchitecture-20261201.md)。进一步区分原融合设计的扩展代价与SA01阶段化实现的成本；含四组可复现图表。

## 1. 比较之前先固定对象

| 对象 | 固定版本与证据 | 可以据此判断什么 |
|---|---|---|
| 原论文FSA | arXiv `2507.11331v4`，MICRO 2026官方议程 | 论文方法及所述评估，不等同于70MHz板卡完整LLM结果 |
| ICT历史original | 本地 `original`=`474e92dc018df7a7a818aa329db967ebb829108c`；Chipyard源 `54671054fedcd2c1f65bb2dd6939abdaf8071814`，FSA gitlink `f4051d9e6e1aac80b74fee9c9cff0096e19f7acf` | 我们恢复的历史代码；该kernel无causal参数 |
| 当前上游FSA | `3d2c70b6c365deddc099bee72c72150895a3da45`，2026-12-01读取 | 已有causal参数、future tile跳过和对角块硬件mask；不是历史original，也不据此认证所有decode/tail语义 |
| 本项目legacy优化路径 | A70/A100/A150及IFETCH历史版本 | 原指令/融合路径的优化；旧d16非因果18ms结果属于该类 |
| 当前标准SA01硬件 | `fa8d586c533398c2ed31a66bf5ef022d1d6d5975`，实验bit SHA256 `91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43` | 实际标准模型板测所用硬件；不是在旧IFETCH镜像上换Python即可运行 |
| 本次源码审计 / 最近性能样本 | 审计 `d986fc0a5aee9cff5181b58444674e862a83a497`；Python/native样本源码 `75b493ed` | 文档/审计版本与测量版本分别固定；相关SV及AXI4StandardAttention文件与硬件pin一致 |

来源：[历史provenance](../history/NM37/source-provenance.json)、`git show 474e92dc:docs/baselines/original-provenance.json`、[上游固定代码](https://github.com/VCA-EPFL/FSA/tree/3d2c70b6c365deddc099bee72c72150895a3da45)、[当前交付记录](../standard-attention/final-delivery-review.md)。论文定位见[精读记录](related-work-20261201.md)。

必须撤回泛化表述“原FSA不支持causal”：历史kernel缺接口、论文性能评估未使用mask、当前上游已有mask，是三个不同事实。也不能从论文只测试d128推出数学上必须d等于阵列尺寸；冻结kernel的维度约束须以对应代码为准。

## 2. 算术、数据流、存储与调度边界

下表描述具体实现，不把某一路线的限制推成所有脉动阵列的限制。

| 维度 | 历史legacy FSA / 本项目legacy分支 | 当前标准SA01 | 研究中必须控制的变量 |
|---|---|---|---|
| 算术 | 既有EasyFloat元素/累加类型、阵列内EXP2近似、CMP和accumulator路径 | Q/K为FP16，V为FP32；FP32跨维度score累加，独立softmax/PV/归一化；输入有限正常数/零，存在tiny-score guard，PV/exp有FTZ策略 | 精度、支持域、归约顺序、近似和FTZ不能随着映射悄悄改变 |
| 逻辑维度 | 历史入口d=sa_rows；kernel约束bc=d；固定布局/scale | 固定16×16阵列，d16/64/128按16维切分 | 比较同一语义/维度；不把不支持的工作负载记为无限慢 |
| 计算位置 | 复用阵列执行score和value等融合运算，配套CMP/accumulator | QK使用真实阵列；另外16-lane PV FMA与softmax/normalizer | 阵列复用与外部单元方案必须计入各自资源/吞吐 |
| 查询通道 | 既有波前映射；QK时物理列对应query、行对应feature | QK沿用列=query；后级向量lane=query；decode仅一个有效query，仍补齐16 | 1/16是查询通道占用的结构事实，不等于整板功耗或全部单元利用率 |
| 片上状态 | scratchpad、PE驻留值、CMP和accRAM；软件双缓冲/信号量 | score、max/denominator、PV历史/工作bank；单活动tile上下文 | 状态字节数、端口数、归属、依赖和提交时刻 |
| KV复用 | 历史程序已有KV双缓冲；不因此等价于跨decode步缓存服务 | prepared-GQA只复用本次主机打包；每个Q head仍上传KV；跨调用无板端KV缓存协议 | 区分主机缓存、HBM驻留、片上驻留；明确寿命与读写流量 |
| 提交 | legacy指令流；后续IFETCH另有板端取指 | 每tile上传QK/V、26word descriptor、START、wait、ACK | descriptor队列不等于已有IFETCH可直接复用；需要新ABI/上下文保证 |
| 流水 | 原波前内融合，与A100新增寄存器调度配套 | controller阻止下一tile提前进入；同tile的发送/接收可交接重叠，但softmax/PV各自收齐输入后计算；PV的SCALE/ACCUM依赖提交间隔5拍 | 算术延迟、发射间隔、有效工作、跨tile并发分别测量 |
| 模型边界 | 旧小矩阵/非因果attention验证 | 真正FPGA attention回到模型；投影、RoPE、MLP、LM head等在CPU | 不能写成整模型在FPGA上执行 |

主要代码定位（行号按审计pin）：[编译期接口替换](../../generators/fsa/src/main/scala/fsa/AXI4StandardAttention.scala)，[主机调度](../../examples/standard_attention/backend.py)，[控制协议](../../examples/standard_attention/mmio.py)，[tile控制](../../prototypes/standard_attention/controller_attention.sv)，[PV](../../prototypes/standard_attention/pv_accumulate.sv)，[打包布局](../../examples/standard_attention/qk_layout.py)。精确行范围与哈希见[证据索引](evidence-20261201.json)。早期checkpoint注释可能过时，以连接关系及当前验收为准。

## 3. 贡献边界表

“已有覆盖”表示该宽泛主张已有直接相关机制，不表示外部实现与我们完全一样；“候选”也不表示已证明新颖。

| 想做或已做的事 | 已有覆盖 / 本地事实 | 当前应如何定位 | 升级为研究主张还缺什么 |
|---|---|---|---|
| 单阵列融合attention | FSA；FuseMax | 沿用的核心思想 | 新约束、新映射或新的资源/性能界限 |
| 给FSA加causal | 当前上游已存在对角mask | 版本集成与语义正确性 | 不能以“首次支持causal”为主张 |
| 迁移、提频、native提交 | 本项目已完成的工程改进 | 可信平台和强基线 | 如研究自动变换，需另有可泛化方法，当前手工改动不够 |
| GQA共享KV、head合并 | FlashInfer正式补充材料A | 必须比较的常规方法 | 不同KV组、独立状态和端口约束下的新机制 |
| 形状感知tile/阵列组织 | FlightLLM的MM/MV；FlashInfer的选核/计划；PLENA的扁平阵列、head分区与设计空间选择 | 强静态/启发式基线；不将静态DSE称为任意形状运行时自适应 | 为什么现有选tile/MM-MV/扁平阵列方案不能解决目标问题 |
| 批量/持久任务执行 | FlashInfer、PLENA、FlightLLM等 | 消除细粒度控制开销 | 队列本身不是贡献；需有新执行语义或可验证的调度优势 |
| 多上下文交错 | FuseMax、NeuPIMs有不同层次先例 | 可借鉴方法 | 必须说明新状态模型/独立性条件，而非仅“加流水” |
| 板端KV驻留 | 存储层级与对象必须细分 | 首先是流量优化基线 | 动态生命周期、资源约束下的新决策或新下界；不能只换存放地点 |
| 固定小阵列支持d64/128、真实模型 | 当前SA01的已验证能力 | 原创工程成果，尚非论文贡献证明 | 同语义强基线下的面积、延迟、能耗及数值优势 |
| 维度切分、KV共享范围、在线状态联合映射 | 本次未确立已有工作完全覆盖或明确空白 | **候选研究问题** | 精确机制、成本模型、相关artifact比较与反例 |

对应论文及章节集中在[精读记录](related-work-20261201.md)，避免将论文不同工艺/精度/模拟口径的headline加速比直接拼成性能表。

## 4. 从当前代码提出可证伪问题

**候选RQ：在固定总算术、存储及端口预算、带宽和数值策略下，如何联合选择维度切分、查询通道映射和在线状态驻留，让小型attention引擎在prefill及decode中取得优于常规优化方案的效率？** 外置PV、softmax、normalizer必须计入总FMA/乘法能力及DSP/逻辑面积；无法严格等资源时报告等面积或Pareto，不能仅以PE数量不变声称公平。

这比“把GQA head拼起来”更窄，也更难。共享同一KV head的query可共用K/V；不同KV组不能无代价共享输入。填满查询通道可能增加K/V供给端口与上下文存储，压低频率；追求KV复用又可能留下空通道。应比较成本，而不是预先指定动态调度必胜。

拟检验三条假设，均未新增实验：

| 假设 | 直接对手/反例 | 必须得到的证据 |
|---|---|---|
| d与物理阵列大小解耦后，融合损失可被低成本状态组织显著回收 | 当前独立PV；复用原阵列的直接扩展；FuseMax式上下文存储 | 同精度下score/PV发射率、状态/端口/路由成本，不能只看频率 |
| KV复用范围与通道占用存在不能由静态GQA合并完全解决的权衡 | 静态GQA融合、形状专用tile、扁平阵列 | 对GQA比、d、query/KV长度扫描，显示收益与失效区 |
| 新机制能在去掉常规主机开销后仍改善端到端 | native+批量控制+KV驻留+合理依赖交错 | 归因清楚的消融及系统关键路径；若收益消失则否定主张 |

“新机制”暂不限定必须复用同一阵列做PV。应比较单阵列融合、分离PV、分区/上下文交错的成本后再选择；不能为了继承论文口号牺牲最优设计。

## 5. 已有测量能够支持什么

[native板测](../standard-attention/native-submit-results-20261126.md)中Llama128输入/128输出，请求均值420.87s，控制提交47.08s、等待162.52s；对应请求P50为420.54s，CPU P50为33.17s。这证明当前系统仍慢，**不证明任何通用加速器必然受同样瓶颈限制**。

只消除提交且其他项不变的上界是420.87/(420.87−47.08)≈1.13×。wait包含轮询及设备响应；尚无阶段硬件cycle/bubble证据。head外时间也含adapter转换/检查，不应当成不可优化的模型时间。CPU参考是4线程FP32 eager，需另建优化性能基线。

后续对照需分四层：历史legacy仅作演进记录；当前SA01作正确性基线；常规批量/KV复用/发射优化作强基线；新机制单独作增量。原FSA仅能在双方支持的语义交集比较，不支持的场景记为不适用。外部ASIC/PIM模拟结果可作机制参照，不与本板绝对tokens/s直接相除。

## 6. 第一阶段验收与尚未闭合项

- 已完成：六篇定向全文阅读；版本/评估类型核验；历史/当前上游/本地SA01对照；贡献边界和候选假设。
- 已完成：本地代码、源版本与已有结果核对；原论文概念不被错误扩展为全部实现限制。
- 未完成且不在本阶段：外部artifact复现、全领域穷尽检索、新性能计数器、强工程基线实施、新RTL/布局布线/板测。
- 尚需决定：新机制精确到什么映射/状态变换；是否优于静态GQA和形状专用方案；实际瓶颈是否仍存在。
- 论文版本问题：FSA v4的部分headline数字在摘要/正文有口径疑点，暂不用于定量横向结论；正式比较需核最终出版稿、图表及artifact。

下一阶段的入口是测量方案与强基线定义，而不是立即宣称创新或开始大规模RTL改写。本阶段没有访问151设备、修改原实验输出或push。
