# 从通信/执行画像到可证伪的架构研究

2026-12-01；本记录为任务分解和候选研究方案，不是新性能结果或新颖性证明。
依据本地代码、已归档板测、MET1仿真及本轮失败的routed报告；三路独立只读审计交叉核验。
未访问板卡、未修改硬件、未push。现有软件/RTL正确性工作继续保留。

## 1. 目标与当前最重要的判断

候选中心问题：**在固定总算术、存储容量/端口和带宽预算下，如何联合组织在线attention
状态、KV共享和查询映射，让小型引擎同时适应prefill/decode，而不把提高并行度的收益
耗费在状态搬运、通信往返和跨区域布线上？**

当前已经发现具体实现低效，但尚未证明是已有方法无法解决的普遍问题。
应先建立强常规基线，再判断是否需要新的联合机制。修复复位、批量描述符、KV驻留、
GQA合并、feature交错都有工程价值，不能仅凭组合数量称为论文创新。

两条工作线：

```mermaid
flowchart LR
 A[修复MET1复位时序] --> B[整板验收与新仪表板测]
 C[现有日志与主机通信审计] --> D[控制/传输/设备阶段画像]
 B --> D
 D --> E[批量执行/KV驻留/静态GQA/简单交错强基线]
 E --> F[验证状态/复用/端口冲突]
 F --> G[联合机制与等预算评估]
```

研究对象是当前标准SA01，不能把旧legacy d16非因果18.54ms/362.17ms、IFETCH的4.7%
bubble或旧70→150MHz提升搬到标准模型表中。原FSA融合阵列和当前SA01分离后处理也须分别标识。

## 2. PCIe：已知问题是粒度和重复，不是已证实链路饱和

当前控制和数据路径：

```text
CPU QKV/RoPE → 每tile打包 → XDMA H2C → HBM → SA01计算 → HBM → XDMA C2H → CPU后续层
                           ↑
CPU每tile：26字shadow写/逐字读回 → START → 轮询完成 → ACK → 才开始下一个tile
```

代码中NM37是Gen3 x8配置，XDMA M_AXI256bit@250MHz，经过时钟转换进入DUT150；
XDMA和计算核共享HBM AXI_00路径。DUT接口的4.8GB/s仅为32bytes×150MHz的理想单向
载荷上界。本次未重读实际LnkSta，不能认定现场协商必为Gen3 x8，更不能把低应用带宽当降速证明。

来源：[板级配置](../../fpga/src/main/scala/nm37/CustomOverlays.scala)、
[主机tile循环](../../examples/standard_attention/backend.py)、
[XDMA接口](../../examples/standard_attention/xdma_transport.py)、
[描述符协议](../../examples/standard_attention/mmio.py)。

| 已确认行为 | 影响 | 应怎么区分原因 |
|---|---|---|
| 每tile两次阻塞pwrite，每个末tile一次pread | 小事务固定开销、主机/设备难重叠 | 扫传输大小；记录调用延迟、payload、CPU时间、方向与并发 |
| 26shadow字逐字写/读，正常submit共27写29读 | 56次MMIO API操作/tile，非56次syscall或TLP的测量 | native与Python相同事务；批量队列才改变协议粒度 |
| 每tile同步wait/ACK、复用同一workspace | 提交下一工作被主机往返串行化 | 比较等语义逐tile、预驻留、批量执行，并分别保留E2E窗口 |
| 未完成时默认sleep 100µs再轮询 | 完成发现延迟可能大于小tile执行时间，OS调度还会加延迟 | 记录轮询次数；对照短间隔/有界自旋，保留超时、状态核验和CPU占用 |
| 每Q head/每decode重复上传历史KV，Q也随KV tile重复上传 | 同组KV共享和长期寿命未反映到PCIe协议 | 统计unique bytes和actual bytes，按Q/K/V/O分别归因 |
| 单HBM入口、核与XDMA共享 | 理论可能竞争；现在也可能因为顺序执行根本不饱和 | 增加重叠后再测双方backpressure和带宽，不能假设必有收益 |

不能直接删掉shadow读回换取速度：当前mmap路径不能呈现全部AXI写错误，读回是协议完整性
的一部分。新队列要用原子descriptor所有权、job/context/epoch、完成状态等替代旧检查职责。
AMD文档也把AXI-Lite控制口定位为配置/状态访问；它不自动提供高吞吐任务队列。
[AMD PG195](https://docs.amd.com/r/en-US/pg195-pcie-dma/Feature-Summary)。

当前MMIO已是持久mmap，不能重复把“缓存mmap”列成未完成的优化。`poll_seconds=0`在
现有实现中仍调用`sleep(0)`，是让出调度，不等于无系统调用的忙轮询；实验必须记录真实策略。
100µs也不是每tile固定额外成本：若首次读取已完成就不会sleep，需采样实际轮询次数。

### 已测均值和精确调度重建

Llama-3.2-1B-Instruct、batch1、128输入/128输出，native提交、causal prefix；
10次正式请求。请求均值420.869s，中位数420.542s；同批CPU中位数33.166s。
TTFT P50=12.402s，decode=0.311token/s，含prefill=0.304token/s。
CPU是4线程FP32 eager，后续还需优化CPU性能基线。

| 阶段 | 均值s | 对结论的限制 |
|---|---:|---|
| 输入准备 | 38.867 | 含打包/检查，需继续细分 |
| 上传 | 58.870 | 调用耗时，不能全归PCIe线速 |
| 控制提交 | 47.078 | native已优化，仍有读回和协议往返 |
| 等待 | 162.518 | 混合设备执行、主机轮询和调度，不是纯硬件时间 |
| 下载 | 6.765 | 调用耗时 |
| head内部其余 | 52.078 | 残差，尚未独立归因 |
| head外部 | 54.694 | 含模型/adapter/框架，不全部是MLP |

来源：[已归档native板测](../standard-attention/native-submit-results-20261126.md)。
按该已验收prefix调度重建，每请求829,440tiles、1,658,880次pwrite、69,120次pread、
46,448,640次submit MMIO API操作（不含wait/ACK）。上传6,794,772,480B，下载283,115,520B。
以同组十次请求的上传/下载阶段均值换算，上传调用期间约115.42MB/s、下载约41.85MB/s；这是**应用payload速率**，
没有测到链路occupancy/TLP。此次从归档review和planner重建，没有重新读取远端所有原始日志。

只消除提交而其他项不变的理想上限：420.869/(420.869−47.078)≈1.126倍。
不把这个单项上界外推为批量执行的总上界，因为批量执行还可能改变供给空闲和数据复用。

### 一个有边界的通信下界示例

Llama式32Q heads/8KV heads、d=dv64、单层单decode步。令L=1024为该步参与attention的
KV总长度，**包含当前新token**；不是追加之前已有1024个token。当前布局载荷为
`Hq × (ceil(L/16)×64(d+dv)+64dv)` = 16,908,288B，约16.125MiB。

若已驻留全部历史KV、紧凑上传新Q、新K/V且紧凑下载O，载荷变为
`2Hq*d + Hkv*(2d+4dv) + 4Hq*dv` = 15,360B（15KiB）。
这是**目标接口的稳态载荷推导，不是已实现带宽或1100倍性能加速**；初始化、metadata、
CPU投影/MLP、设备计算仍要计入完整请求。HBM仍需读历史KV，PCIe省流量不等于HBM也不访存。

全16层KV容量在1024/4096/8192历史长度分别48/192/384MiB。当前transport仅允许256MiB
workspace；8192需要先扩展地址/容量合同，4096也要给其他工作区留空间。物理HBM容量大
不等于运行时已能安全分配。这个容量约束会限制同时驻留的请求数。

层间存在CPU的输出投影、残差、MLP和下一层QKV依赖；第一步应是一层全部heads/KV tiles
一次任务，而不是无依据地把各层attention同时执行。

## 3. 执行气泡、无效算术与STA必须分开

| 层次 | 当前依据 | 最直接的动作 |
|---|---|---|
| 主机供给停顿 | 单tile提交/等待 | 批量描述符、有效期明确的workspace、异步完成 |
| 单tile阶段串行 | QK收齐后启动；softmax/PV有完整输入栅栏 | score/state缓冲和跨独立上下文流水 |
| 算术依赖间隔 | PV每5拍，softmax每轮14拍 | 先交错独立feature，再考虑head/context，不增加FMA掩盖问题 |
| 无效query lane | decode单query只用1/16 | 同KV组GQA映射；不同组要付独立供数成本 |
| 末tile背压 | 倒数在PV开始发布后才启动，16行准备约912拍 | softmax确定denominator后提前倒数，单独消融 |
| 接口等待 | 每reader一个booked burst，AR衔接有空拍 | 测暴露Rgap后决定outstanding/prefetch，不先盲目扩FIFO |
| 静态时序 | 本轮4条reset recovery负路径、97%左右布线延迟 | 复位同步链/分发物理修复，属于必须完成的工程门槛 |

V读取与QK计算/score/softmax已有重叠；不是所有访存都串行。PV的history/work两bank
保证提交原子性，不代表两个可独立执行的tile上下文。当前MET1 d16仿真窗口3274拍、
PV输出背压958拍、normalize反馈928拍部分重叠，不能相加成1886拍总损失，也不能当板测。

例如PV d64每tile仅算术就占5440拍，8192B输入在256bit接口理想载荷仅256拍；该比较
不能测出实际HBM延迟，但说明“HBM标称带宽不够”不是默认解释。提高算术发射后瓶颈可能迁移。

反馈延迟L、C个独立状态、算术最小II为IIa时，理想发射间隔下界可写作
`II >= max(IIa, ceil(L/C))`，还需加入状态读写端口、供数和输出约束。
因此优先用现有独立feature覆盖5拍反馈；保留每feature的key累加次序，不必先改变归约精度。
单纯加FIFO既不创造独立状态，也不解决状态bank端口冲突。

当前PV以16路每拍独立FMA为分母，q1且II5只有1/16×1/5=1.25%的操作槽位比例。
这不是全板利用率或98.75% bubble；反馈期间算术流水仍可能在工作，mask和额外SCALE另计。

## 4. 一个中心问题下的三类机制

| 机制候选 | 具体实现边界 | 强常规对手 | 真正待证的研究点 |
|---|---|---|---|
| 任务与状态驻留 | 层/组任务描述符、KV增量追加、epoch/context身份、完成队列、窗口所有权 | 批量队列+固定KV驻留 | 不同形状/容量下，如何选择任务粒度和状态寿命，避免CPU往返与大量临时状态 |
| 独立状态交错 | feature先交错；再按m/l/O依赖交错query/head，QK/PV阶段允许受控并行 | 固定轮转、提前倒数、静态双缓冲 | 用多少状态/端口才能隐藏延迟，如何避免bank冲突和回压循环 |
| KV共享感知映射 | query位置/head/KV组显式标识，选择同组融合、跨组分区或分时 | 静态GQA融合、prefill/decode专用映射 | 填满query lane与KV共享是否有冲突，能否在端口/路由预算内优于静态方案 |

跨head融合不能只把张量行拼起来：当前lane位置隐含query绝对位置；新映射必须保留
每lane的query位置、head、KV组、mask及独立m/l/O。在线max更新后对旧O重缩放一次的
语义不能因并发或多V片而重复/漏做。保持FP16 Q/K、FP32 V/状态/既有近似合同作第一轮比较。

**候选创新应是这些选择之间的联合约束和可验证解法，而非三个常规功能的清单。**
若静态GQA+feature轮转已经解决所有相关shape，停止做复杂自适应调度，把结果作为强平台基线。
如果资源允许用固定分区达到同等性能，也不能以动态方案更复杂为优点。

相关工作的直接重叠：
- [FlashInfer补充材料A](https://proceedings.mlsys.org/paper_files/paper/2025/file/dbf02b21d77409a2db30e56866a8ab3a-Supplemental-Conference.pdf)：同KV组Q heads融合与query维合并。
- [FuseMax](https://arxiv.org/abs/2406.10491)：attention状态/遍历次数/融合映射及利用率。
- [FlightLLM](https://arxiv.org/abs/2401.03868)：FPGA MM/MV映射、驻留与编译执行。
- [PLENA](https://www.pure.ed.ac.uk/ws/portalfiles/portal/686985736/WuetalISCA2026CombatingtheMemoryWalls.pdf)：扁平阵列、多head组织与存储/计算协同。

本次重查上述一手来源，不代表穷尽最新文献或外部artifact复现。

## 5. 工作分解、并行与验收

| 包 | 实施任务 | 产物/验收 | 依赖 |
|---|---|---|---|
| W0 | 核对4条复位路径的网表/同步链；针对分发/属性/局部结构修复 | 启动回归、完整PnR、150/100时钟、setup/hold/pulse通过；保留失败DCP | 立即可做 |
| W1 | MET1小任务守恒、开/关扰动；补主机调用trace、仿真阶段trace | raw counters+timeline，不能把first/last拼成完整事件流 | 软件先并行；新板测需W0及新bit确认 |
| W2 | PCIe链路只读确认、MMIO/DMA大小/方向扫描、轮询策略及上传/计算重叠对照 | 延迟-大小曲线，CPU占用，应用/接口两层带宽，p50/p95及独立板内区间 | 主机工具并行；DMA测试使用专用保留区 |
| W3 | 批量descriptor ABI和KV会话协议，先最小固定容量/单请求 | 正常/错误/复位epoch/短传输/背压测试，端到端流量与时间对账 | W1/W2定瓶颈；与W4接口协同 |
| W4 | PV feature交错1/2/4/8，提前reciprocal独立A/B，静态GQA映射 | 数值顺序、issue/有效lane、周期、同资源实现与频率 | 可先仿真，与W3并行 |
| W5 | 端口/状态/共享约束模型与映射选择 | 对强静态方案、简单轮转和小规模oracle的差距，未见shape预测 | W3/W4强基线后决定是否继续 |
| W6 | 三模型重复推理、消融、面积/能量/Pareto、可复现交付 | TTFT/decode/含prefill与分段时间，所有输入/版本/hash与失败区 | 所有保留机制完成 |

三路子任务划分：A负责W0/W1设备计数；B负责W2/W3通信与状态接口；C负责W4及W5模型。
集成方冻结ABI/数值合同、验收对照和资源/时序、统一模型基准。当前已完成的是三路只读审计，
表中后续实现尚未完成。每包独立提交与结果目录，不覆盖已有构建/板测，不自动烧录、不push。

### 实验矩阵与继续/停止条件

1. **控制来源剥离**：当前native → 同数据预驻留 → 批量任务。预驻留可测设备上限，但
   完整E2E必须计初始化/上传；报告冷启动、稳态、摊销三个边界。若设备idle高但Rgap低，
   优先控制供给；若PV反馈/背压主导，优先调度。
2. **依赖来源剥离**：FMA不增加，交错数1/2/4/8；提前reciprocal独立开关。若固定轮转
   已充分隐藏等待，不能把复杂调度作为必要贡献；若端口/布局压低Fmax，则记录性能-面积取舍。
3. **共享与占用冲突**：q=1/2/4/8/16，GQA比1/2/4/8/16，d/dv16/64/128，
   KV128/512/1024。4096/8192仅在扩容量/长度合同后进入板测，否则只作明确标注模型预测。
   先选正交代表点，避免无意义全笛卡尔积；跨组供数/状态bank扫描用仿真探索，再选实际PnR。
4. **联合机制证伪**：比较独立最优启发式、静态分区、简单轮转、小规模离线oracle。
   若收益来自增加DSP/LUT/状态端口、降低精度或换计时窗口，不能计为调度机制贡献。
5. **端到端必要性**：CPU其余模型计算仍在关键路径；报告真实加速范围和不可避免的层边界。
   FPGA方案若只在长上下文/多请求有优势，就明确限定适用区，不用短任务弱基线包装全面优势。

## 6. 测量与论文交付的最低内容

- 主机：准备、校验、打包、DMA、doorbell、轮询/完成、下载/转换；保留非重叠区间和残差。
- 设备：core空闲/忙、各阶段互斥状态、feedback、输出背压、issue数、有效lane、AXI实传。
- 缺口：MET1无QK逐PE有效统计、Q/K/V独立字节归因和完整事件trace；这些要用补充instrumentation
  或仿真测量。FPGA时钟与host时钟不同，未做同步校准不能直接相减对齐时间戳。
- 资源：算术之外的状态bank、队列、CDC、复制/路由成本也计入；报告总LUT/FF/DSP/BRAM、
  最终Fmax与多实现种子稳健性，不把slack直接倒数当Fmax。
- 性能：模型、input/output tokens、batch、TTFT、ITL/TPOT、decode tokens/s、含prefill
  tokens/s、CPU核数；重复采样、跨批次交错、波动区间。p99需足够样本，不能拿10次推断尾延迟。
- 对手：当前SA01；强常规优化SA01；同精度/预算扩展融合FSA；优化CPU/可获得GPU。
  外部模拟ASIC/PIM只比较机制或统一模型，不能直接除以本板tokens/s。
- 论文核心产物：可重复的瓶颈规律、明确机制/模型、强基线之上增量、消融和失效区。

若以“通用评估平台”独立成文，需另选至少一种独立加速器验证接口/测量/归因的可移植性，
并证明能改变设计判断；目前只通用于记录格式，不能把FSA的bubble语义强加到所有设备。
平台建设与FSA机制研究可互相支撑，但不宜在同一篇文章里堆砌两个未经验证的大主张。

## 7. 复算与证据入口

```bash
python3 docs/research/analyze_communication_bounds.py
```

[派生数值](figures/communication-bounds-20261201.json)只读使用归档review并重建精确调度，
不包含新板测。[MET1物理失败与资源](device-metrics-validation.md)、
[算术/数据流推导](sa01-microarchitecture-20261201.md)、
[研究边界](attention-boundary-20261201.md)分别给出证据等级和限制。
