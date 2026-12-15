# MET1 实现与验收记录（2026-12-01）

> 状态更新（2026-12-15 发布整理）：本文保留 12 月 1 日初版实现及首轮验收的历史记录。
> 后续已完成[复位路径修复、150MHz 布局布线与实验 bitstream 导出](met1-reset-repair-20261202.md)，
> 并完成[12 月 3 日的 224 次 attention 板测](met1-board-profile-20261203.md)。
> 下文的“尚未完成”描述对应当时阶段，不代表当前仍在等待构建；复现命令和原始失败证据保留。

已在 `codex/sa01-device-metrics` 独立工作区完成第一版实现。旧 SA01 源码工作区、
bitstream 和板测目录未改动；未 push，未访问或烧录板卡。

## 本次实际修改

- 四个后处理阶段增加观察输出；各级透传至裸 MMIO 和板级 guarded wrapper。
- 72 项 64-bit 计数/时间戳，支持请求级 START/STOP、冻结读取、epoch、饱和及部分窗口标记。
- 统计共享 AXI 外侧真实握手，并独立跟踪 outstanding，支持 W 先于 AW 等合法顺序。
- 原 SA01 mailbox 增加 MET1 保留地址扩展；不改 descriptor、ready/valid、浮点/PE 流水。
- Python 后端复用原 transport；只有显式 `--device-metrics` 才访问新计数器。
- 模型 runner 按完整 FPGA 请求采集，正常路径默认不启用；每个窗口及时写 JSONL，
  最终输出 JSON 汇总，保留异常窗口，不做设备 reset/retry。

审查修复了两处测量问题：排除的 START/STOP 边沿若恰有新事务，必须标记 partial；
长 benchmark 必须逐窗口落盘，避免后续进程中断丢掉已完成测量。

## 已完成验收

| 验证 | 结果 | 能证明的范围 |
|---|---|---|
| 新 Python observer / runner | 25 项通过 | 模拟 transport / 轻量模型桩，协议、计时边界、异常与日志持久化 |
| 原 MMIO / backend / transport | 20 项通过 | 实际 Torch 软件测试，原调度/输入验证和默认路径回归 |
| 观察器 RTL | 64-bit 和 8-bit 两组通过，各397测试边沿 | 精确值、饱和、冻结、同时AXI事件、跨窗口和故障 |
| 阶段事件 RTL | 两种 normalize 编译变体通过 | 真实FSM、算术协议桩，不是数值验证 |
| MMIO + 真正生成算术 RTL | 29 tiles / 17 final jobs / 2 faults | d16/64/128、causal、padding、多tile；计数对独立bus monitor |
| guarded + 真正生成算术 RTL | 29 tiles / 17 final jobs / 6 faults | 同上，并验证实际板级guard路径 |
| 自包含封包，旧控制路径不启用MET1 | 29 tiles / 17 final jobs / 6 faults | 新包保持默认attention执行可用 |
| NM37 三种配置 elaboration / 结构审查 | 通过 | 旧默认RTL保持，standard一个core、256PE，AXI连接检查 |

真实算术 RTL 回归中观测到的最大输出绝对误差为 `2.59773347e-5`，针对测试向量和
真 exp 参考；不将它外推为所有输入或模型误差界限。
[原始数据、日志与来源索引](evidence/device-metrics-20261201/validation.json)均随代码保存。

## 一条可核验的仿真画像

下表来自 guarded 回归的第一个完整无 mask tile：query/key=16，head/value dimension=16。
AXI 存储模型注入响应间隙和背压，**不是实际 HBM 板测**。

| 指标 | cycles / 数量 |
|---|---:|
| 整个 START/STOP 观察窗口 | 3,274 cycles |
| core busy / idle | 3,035 / 239 cycles |
| PV arithmetic residency | 1,360 cycles |
| PV fixed feedback wait | 544 cycles |
| PV 输出背压 | 958 cycles |
| normalize feedback wait | 928 cycles |
| AXI R gap | 104 cycles |
| PV group issue / 有效 MAC lane | 256 / 4,096 |
| 本接口 AXI 读 / 写载荷 | 2,048 / 1,024 bytes |

可以确认仪表能区分反馈等待、下游背压和读响应间隙。PV 背压与 normalize 的串行
倒数/输出调度相符；这些类别会重叠，不能相加或替换成“整体 bubble”。
当前不能据此声称板上已经消除访存瓶颈，也不把这个小 tile 的周期折算为 LLM tokens/s。

![真实RTL仿真计数与事件锚点](figures/device-metrics/met1-simulated-tile.png)

图的上半部分是独立阶段直方图，不是各阶段连续运行的甘特图；下半部分是成功传输
的事件锚点，不表示结果最早有效时刻。可从原始JSONL重新生成：

```bash
MPLCONFIGDIR=/tmp/sa01-metrics-mpl python3 docs/research/render_device_metrics.py \
  docs/research/evidence/device-metrics-20261201/guarded-metrics.jsonl \
  --out /tmp/sa01-metrics-figure
```

## 从源码复现本阶段

在本分支工作区、已配置的相同 Scala/Chisel/EasyFloat 工具环境执行。脚本创建新目录，
只读复用已安装工具/依赖；不覆盖已有产物。

```bash
python3 -m unittest discover -s examples/standard_attention -p 'test_device_metrics*.py' -v
python3 prototypes/standard_attention/test_device_stage_events.py
bash prototypes/standard_attention/run_attention_metrics.sh
bash prototypes/standard_attention/run_attention_mmio.sh
bash prototypes/standard_attention/run_mmio_attention.sh
bash prototypes/standard_attention/run_guarded_mmio_attention.sh

# PACKAGE 必须不存在；FSA_TOOL_JAR / FSA_MAVEN_CACHE / FSA_CONST_PYTHON 可显式指定已安装依赖。
export PACKAGE=/absolute/path/to/new-met1-package
bash prototypes/standard_attention/package_attention.sh "$PACKAGE"
bash prototypes/standard_attention/run_packaged_attention.sh "$PACKAGE"
bash prototypes/standard_attention/run_nm37_elaboration.sh "$PACKAGE"
# 将上一步打印的新目录赋值；不要指向旧 SA01 elaboration。
export ELAB=/absolute/path/to/new-met1-elaboration
python3 prototypes/standard_attention/audit_nm37_elaboration.py "$ELAB"
python3 prototypes/standard_attention/run_frozen_implementation.py "$ELAB"
```

## 物理和板级验收边界

本记录中的已通过项不包含布局布线、时序/资源开销或板上 MET1 验证。计数器虽然不反馈
运算通路，新增扇出、64-bit 累加和读出选择逻辑仍可能影响布局布线，不能宣称零开销。
需检查新实现保持 DUT150/APB100、setup/hold、DRC及实际资源，再导出独立测试 bit。
用户确认烧录新 bit 后，先核验 MET1，再跑 attention 的小尺寸/长序列和模型分阶段测量。

板上测量要保留原模型/input/output token口径，分别比较仪表关闭与启用的端到端耗时，
同时报告 TTFT、decode tokens/s、含prefill吞吐、host分段时间、设备busy/idle及阶段计数。
不将输入准备/上传或计数读取移出窗口后，冒充端到端优化收益。

## 第一轮物理实现已结束：复位 recovery 未通过

功能实现提交：`55f13764`。封包 SHA256：
`4ea68932ca02a0210ee87657a695c20e1d8836b17b99d708741fd01705c67df1`。
NM37 全新实现于北京时间 2026-12-01 17:32 结束，退出码为1。
所有553,985条可布线网络已完成、routing errors为0；已生成 `post_route.dcp`，
但最终时序门禁失败，没有导出 bitstream：

- elaboration：`/tmp/fsa-nm37-attention-elaboration.7FZp8t`
- 实现输出：`/tmp/fsa-nm37-standard-implementation.BSEXE4`
- 冻结驱动记录：`/tmp/fsa-frozen-implementation-launch.nzy5al3z`
- 目标：DUT150MHz / APB100MHz；原算术流水、约束目标不变。

| 最终检查 | 结果 |
|---|---:|
| 全局最大延迟 WNS / TNS | −0.513ns / −1.655ns，4个失败端点 |
| 全局 hold WHS / THS | +0.008ns / 0，0个失败端点 |
| pulse width WPWS / TPWS | 0 / 0，0个失败端点 |
| DUT150 同域普通 setup | +0.037ns，0个失败端点 |
| DUT / APB 时钟周期 | 6.667ns / 10.000ns |

4个最大延迟违例均为 **APB100→DUT150 reset recovery**，不是普通算术或计数器数据路径：

- 3个端点：`wrangler/nodeOut_reset_catcher_1/.../sync_0_reg/C` →
  `dutDomain/ram_startup/axiResetN_axiResetSync/sync_reg[0..2]/CLR`，各−0.513ns。
  数据路径5.116ns，其中逻辑0.142ns、布线4.974ns（97.224%）。
- 1个端点：`wrangler/deglitched_deglitch/reg_0_reg/C` →
  `wrangler/nodeOut_reset_catcher/.../sync_0_reg_rep/CLR`，−0.117ns；
  数据路径3.267ns，其中布线3.188ns（97.582%）。

同一器件、工具和 routed 报告阶段，与前一版 PV bank-swap 基线比较：

| 资源 | 前一版 SA01 | MET1 第一轮 | 变化 |
|---|---:|---:|---:|
| 总 LUT | 380,924 | 386,995 | +6,071（+1.59%） |
| FF | 133,849 | 138,328 | +4,479（+3.35%） |
| DSP | 514 | 514 | 0 |
| RAMB36 | 60 | 60 | 0 |

这是整板净变化，包含实现工具的映射/布局差异，不能全部归为观察器模块独占资源。
新增 MET1 会改变布局负载；负路径落在既有复位逻辑不等于它对物理时序没有影响。
DRC 汇总没有 Error/Critical，仍有既有类型的流水/时钟等警告；CDC/约束尚未完成本轮验收。

[本轮完整报告及结构化结果](evidence/device-metrics-routed-20261201/result.json)
已经归档，117份冻结输入哈希逐项复核通过，DCP哈希留存。未改变约束以消除负slack，
未导出/烧录，未把仿真计数冒充板测结果。

下一步核验 DUT/APB reset catcher 和 HBM reset 同步器的实际连接、属性及布局，
修复复位释放的物理实现并做启动回归，再完整实现。不能直接将4个CLR设为false path，
也不能将同源APB/DUT两域整体设为异步来绕过检查。

默认不启用 MET1 的封包回归为226,196 cycles，与现有
[pv-bank-swap基线记录](../standard-attention/pv-bank-swap-review.md)中相同测试的周期和
数值误差一致；这是一项仿真回归对照，不是物理时序或板测性能等价证明。

## 2026-12-02：复位属性修正后的整板实现

新增完整run `/tmp/fsa-nm37-standard-implementation.QhXNqj` 已exit 0；
150MHz setup WNS +0.020ns、hold WHS +0.010ns，setup/hold/pulse失败数均为0，
553850条可布线网络全部完成。资源387071 LUT、138179 FF、514 DSP、60 RAMB36。
该结果替代“当前尚未通过物理时序”的状态，但不删除先前失败run的历史记录。
导出收尾记录见[复位修复报告](met1-reset-repair-20261202.md)。
这仍是MET1观察器版本，未集成PV交错候选，没有新增板级性能数据。
