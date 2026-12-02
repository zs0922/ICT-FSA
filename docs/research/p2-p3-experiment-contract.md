# P2/P3 实验接口与验收合同（设计稿）

日期：2026-12-02。本文是下一阶段设计与实验拆分，不是实现完成或性能结果。
P0/MET1 物理验收与 P1 主机测量可独立推进；本文不修改 RTL、不编程板卡。

## 1. 先确认已经有什么

本次核对了 `examples/standard_attention/backend.py`、`mmio.py`、
`prototypes/standard_attention/{autonomous_attention,mmio_shared_attention,pv_accumulate,normalize}.sv`，
以及 [autonomous 合同](../standard-attention/autonomous-contract.md)、
[MMIO 合同](../standard-attention/mmio-contract.md)、
[研究计划](research-execution-plan-20261201.md) 和 [微架构分析](sa01-microarchitecture-20261201.md)。
早期合同里的“尚未板级集成”是该检查点状态，不能覆盖后续标准路径板测证据。

| 已有能力 | 不能误认为 |
|---|---|
| autonomous controller 自动取一个 tile 的 Q/K、发 LOAD/RESERVE/DOT、等待完成 | 已有多 descriptor 队列或整层任务执行器 |
| MMIO 26 个 shadow words、START 快照、job ID、完成与 ACK | 可连续入队；当前 pending/active/unacked 状态拒绝新 START |
| 在线 m/l/o continuation 与 context/Q identity 检查 | 多个并发计算上下文或多层常驻 KV |
| 主机 prepared KV/GQA 打包复用 | 板端跨 head 共享读取或 decode 增量 KV |
| PV history/work bank 交换 | 两个独立任务同时执行 |
| 原细粒度指令路径已有 HBM IFETCH | SA01 已有批量 descriptor 取指；两者 ABI/语义不同 |
| MET1 提供测量实现和仿真证据 | 已有新的 MET1 板测结果 |

当前 backend 每 tile 两次 upload、一次 submit/wait，最后 tile 下载输出；
PV 保持 feature/key，按 phase 0 发射、3 捕获、4 提交，依赖工作每五拍推进。
本阶段最小目标是分别消除控制往返、重复载荷和算术反馈空槽，不能把三种收益混报。

## 2. 统一实验基线和数值合同

- B0：当前标准 SA01 算术、旧逐 tile native 提交；固定同一模型、输入、频率与计时边界。
- B1：只批量 descriptor，保持相同 packed 输入和单活动 context；它隔离控制收益。
- B2：B1 加板端 KV 增量驻留，保持原算术顺序；它隔离重复载荷收益。
- C1/C2/C3：分别为 feature 交错、提前倒数、静态同 KV 组 GQA，先独立 A/B，再组合。
- Strong：B2 加验证有效的简单 C 机制。后续复杂调度必须与 Strong 比，不仅与 B0 比。

固定 FP16 Q/K、FP32 V、现有 FTZ、reverse-row/slice QK 累加顺序、scale/mask、
PWL64、PV 按 key 顺序累加及既有倒数算法。不改变 PE 深度、FMA 数量作为 C1 首轮约束。
feature/head 之间可以重排，单个输出的浮点依赖链不能重排。先要求独立硬件语义 oracle
位一致；另用 FP64 true-exp/Torch 量化误差。不得用放宽容差掩盖顺序或 mask 错误。
若已有 oracle 包含特定 NaN/Inf 拒绝规则，所有变体沿用；不得静默回退 CPU。

## 3. P2a：最小批量 descriptor 协议

### 3.1 第一版采用有限数组，不直接上无限环

固定一次最多 64 条 descriptor（实验参数，不是吞吐承诺），单生产者、单请求、
单活动在线 context。HBM 中 descriptor 数组和 packed 输入一次写入，再 doorbell 一次。
内部小 FIFO 可预取 descriptor，但计算仍按数组顺序执行；不跨越未完成 context。
之后才比较 1/4/16/64 深度。无需第一步解决环绕、并发提交与多租户。

保留旧 SA01 控制口，增加独立 capability/version 与 default-off 批量入口；未分配地址前
不发布具体 BAR 偏移，不复用保留字段假装兼容。新增 START 只表示接收，不表示完成。

建议 ABI v1（待实现冻结）：little-endian，每 descriptor 128B/32B 对齐，前 26 words
复用现有 tile 字段；剩余 6 words 为 epoch、ordinal、ABI version、3 个保留零。
任务头包含数组地址、count、独占 aperture、epoch、batch ID。全批同 epoch；ordinal 连续。
数组、输入、输出必须在 aperture 内，地址加法用 65 位检查；输出不得覆盖 descriptor、
任何仍会读取的输入或会话状态。不能只检查当前 tile 的局部 overlap。

### 3.2 所有权和提交顺序

```
HOST_OWNED → XDMA 上传完成 → PUBLISHED/doorbell → DEVICE_OWNED
             → 所有已发事务完成 → COMPLETION_PUBLISHED → HOST_ACK → HOST_OWNED
```

上传必须检查短写并完成所有 bytes；不能用一次成功 MMIO 写推断 DMA 完成。
transport 必须明确同步 XDMA 写返回的可见性保证；若驱动/平台不保证，须加实际 fence，
不能把普通 Python 内存屏障当成 PCIe/HBM 可见性证明。发布后 host 不得修改数组或 payload。
暂不允许取消；超时不能释放/复用内存。epoch 区分复位前后任务，不能从旧完成恢复 continuation。

设备依次检查 descriptor 编码/地址/continuation，错误前不能启动该 tile 的访存。
批次未执行 descriptor 可以预读但不能产生计算/写入副作用。completion 队列至少容纳
一个批次结果；如果满则停止接收新任务，不能丢完成。

### 3.3 完成、错误与恢复

批次结果包含 epoch、batch ID、成功 tile 数、first-failed ordinal、error class、
最后已提交 job ID、设备起止时间与计数快照。最终成功仅在末输出最后成功 B response 后发布。
中间 tile 成功仍代表在线状态提交，不等价于最终 O 可用。

发生错误：停止新 descriptor 与新事务发射，已接受 AXI 事务按既有协议排空；
不撤回 VALID、不伪造成功、不尝试 continuation。输出标记无效；已写入 bytes 不是成功结果。
只有可证明 quiescent 或协调 fabric reset 后才能重置；重新运行 96 个 flush 周期，递增 epoch。
不允许 ACK 清错误代替复位。descriptor DMA 自己也需要 RID/长度/RLAST/错误检查和仲裁，
不能因控制读取较小就绕过现有共享读 ownership 规则。

## 4. P2b：KV 会话驻留（与批量控制分开验收）

第一版只支持单请求、固定容量、无 eviction/分页/跨请求共享。会话表至少记录
(session ID, epoch, layer, KV-head, d, dv, capacity, committed length, K/V base/stride, dtype)。
K 为 FP16、V 为 FP32，与当前数值合同一致；容量计算必须包含 padding/对齐和 metadata。
256MiB 软件 aperture 不是整块 HBM 容量，也不保证任意 context 长度均能驻留。

操作为 CREATE → APPEND → ATTEND → RELEASE：

- CREATE 检查所有分配区间、不重叠、容量及维度；失败不产生可用 handle。
- APPEND 指定 expected old length、new length，上传新 token 后才提交长度；重复 APPEND
  不得被当成再追加。失败不增加 committed length，半写区域不能读；必要时重建会话。
- ATTEND 引用 committed version，明确 query 绝对位置、layer/head、KV group、输出范围；
  保留 causal 与有效 query/key mask。运行中不允许覆盖可读 KV；第一版直接串行 APPEND/ATTEND。
- RELEASE 要等完成/排空，随后使 handle 失效；reset 后全部会话失效，不依赖 payload 清零。

当前 Q/K 是混合 packed tile，不能只把旧地址改成“KV 常驻地址”就实现复用。
需要新 reader/packer 把独立 Q 与驻留 K 转成既有 SRAM 布局，且 V 地址生成支持 stride。
先让相同 KV 数据被重复硬件读取，验证 PCIe 去重；随后 C3 才研究同组共享 HBM 读取。
旧 host prepared cache 只减少 Python 打包，不计入 KV 驻留成果。

## 5. P3：三个独立 RTL 实验

### C1：PV feature 交错

维持 16 条 FMA lane，交错数 N=1/2/4/8，各 feature 自有 acc、key index、valid/tag。
每个 feature 仍先 scale 旧 numerator，再按 0..15 key 顺序 FMA。
result 通过 tag 回写；未提交结果不能成为下一依赖输入。V 原来逐 feature 512bit 到达，
需要至少 N 个 feature 的 V/acc 暂存，量化端口、bank、mux 和 BRAM 推断代价。
不先增加 query/head contexts，避免把简单反馈优化和多任务调度混合。

验收：N=1 等价原控制；随机 stalls 下 tag 不串 feature；fresh/continuation/末 tile 均一致；
每拍 issue 数、有效 lane、反馈 wait、读端口冲突可对账。若交错被 V 供给限制，报告无收益，
不能仅用 FMA 理想 II 预测整核加速。

### C2：提前倒数

末 tile softmax 完成且 denominator 稳定后启动 reciprocal，早于 PV numerator 发布。
新增因果上独立的 factor-ready 握手和 context/epoch tag，保存 16 个 factor；不提前归一化
尚未提交的 numerator。非末 tile 不运行倒数，无效行按既有规则跳过，error 优先于发布。
不改变 reciprocal 算法或并行数，先只移动启动时刻。

验收：提前完成、PV 先完成、输出背压、复位/错误四种交错；位一致、有效行 1/16；
用 normalize 起止时间和 PV 输出背压验证重叠收益。不能把原本并行阶段相加算总节省。

### C3：静态同 KV 组 GQA

最小范围 decode q=1、GQA=1/2/4/8/16，同组 query head 映射到 query lanes；
共享 K/V，但各 lane 独立 m/l/o。现有 query_base+lane 通常表示连续 token 位置，
直接塞多个 head 会把 causal 位置解释错：需新增显式 lane position/keep 映射，
同一 decode 时刻所有有效 lane 使用相同绝对 query position。
输出增加 lane→head 映射，保留 Q identity/context 检查。不同 KV 组不混进同一广播，
GQA=4 仅用 4/16 lane 是首轮合法结果，不能声称已填满整个阵列。

先只改变 lane 映射，证明同组 HBM 读取一次；再测试 prefill 退化/专用路径，
不把重复 Q 头或忽略 causal 的“利用率”算有效收益。

## 6. 可执行验收矩阵与停止条件

| Gate | 执行内容 | 必留证据/通过条件 |
|---|---|---|
| G0 旧基线 | 现有 `run_mmio_attention.sh`、`run_shared_attention.sh`、`run_attention_metrics.sh` | 固定源码/tool hashes、通过日志；任何新实验不得替代旧板级回归 |
| G1 ABI 模型 | 新增批次 host/mock 与真实 AXI-Lite+descriptor AXI RTL test | count=0/1/64/65、错 epoch/版本、地址溢出、跨 tile 覆盖、短写、completion 满；错误无非法事务 |
| G2 驻留模型 | 新增 session/reader 单元与整核测试 | append 边界/重复/满容量、reset 陈旧 handle、Q/KV 不等长、错误中止；新旧 payload 结果相同 |
| G3 算术 | C1 N 扫描，C2 独立开关，C3 GQA 扫描 | d/dv=16/64/128，q=1/2/4/8/16，KV=0/1/15/16/17/128/1024；causal/noncausal；独立 oracle 与 bit 对比 |
| G4 背压故障 | 随机 AR/R/AW/W/B stalls、响应错误、输出阻塞、reset | 接受事务守恒、稳定 VALID/payload、无失配 tag、无伪成功；timeout 为失败 |
| G5 物理 | 同器件/工具/时钟/约束完整布局布线 | setup/hold/pulse/CDC/复位边界、LUT/FF/DSP/BRAM/URAM、WNS；不拿综合估计代替 routed |
| G6 板测 | 用户确认烧录的 hash/capability 与独占映射后运行 | 完整请求至少冷启动1、warmup3、计时10；模型/输入/输出/批次/CPU线程固定；无隐式 fallback |
| G7 模型 | Llama/Qwen/DeepSeek 已支持模型与固定 token 序列 | token/logit/attention 数值、调用覆盖；TTFT、decode tokens/s、含 prefill tokens/s、完整请求 P50/P95 |

G1/G2/C1/C2/C3 的新增 harness 尚待实现，上表不是声称这些命令已经存在。
G3 大矩阵先小范围 smoke 再扩大；模型 token 收敛不替代所有 mask/shape 正确性。

## 7. 测量边界与论文候选判断

请求计时从已定义输入开始，到最后 token 可见；分别报告初始化/模型加载/编译缓存冷成本。
warm 数据不能隐藏 KV 首次上传、会话 CREATE、descriptor 上传和 completion drain。
记录 prepare/upload/submit/wait/download，另外设备接收→完成、每 stage 分类周期、
MAC issue/有效 lane、AXI bytes/等待、descriptor FIFO 空/满。host wait 不是纯设备时间；
MMIO API 次数不是 PCIe TLP 实测数。device 各单元周期允许重叠，不跨单元求和为总时间。

每项结果表必须包含 baseline/variant、源码/bit hash、模型、input/output tokens、shape、
频率、资源、precision、计时边界、冷/热、样本数、TTFT、decode tokens/s、含 prefill tokens/s、
请求 P50/P95、载荷 bytes、计数变化与数值误差。先列绝对值，再列同口径加速比。

公平性同时给两组：固定 FMA/DSP/频率的机制 A/B，以及面积预算内各自最佳实现。
新增 buffer/端口/mux 不能免费；若 routed 频率下降用实频算性能，不用预定 150MHz。
无收益形状包括小 KV（批量成本不摊薄）、q16 prefill（原 lane 已满）、GQA1、
容量不足（驻留不可用）、V 受限（交错无法供数）与最终 tile 占比低（提前倒数收益小）。

与原融合 FSA 对照应有两层：
1. 原支持的 d16/无显式 mask 共同子集，同精度能做到时再比；不同精度单独标注。
2. 扩展融合路径达到相同 d64/128、causal/GQA/数值合同后，以实际实现资源/时序比较。
第二层尚未完成，不能用原硬件不支持的形状或理论峰值作分离设计胜出的实验证据。

继续研究的条件是：Strong 后仍出现可重复的状态容量/端口/KV共享/反馈利用率冲突，
且计数器解释收益来源，等预算和真实模型均改善。若简单静态方案已足够，则保留简单方案，
不为“创新”增加调度复杂度；工程补齐与论文贡献分别表述。
