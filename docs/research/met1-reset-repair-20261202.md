# MET1 复位实现修复与并行分析准备

本轮保持 PE、算术、150/100MHz 时钟和复位释放级数不变；不覆盖第一轮输出，
不将 APB/DUT 时钟划为异步，不新增 false path，不自动烧录。

## 诊断纠正

第一轮的四个 recovery 违例不能全部归为跨 SLR 高扇出：

| 路径 | 实际网表位置/扇出 | 第一轮 slack |
|---|---|---:|
| APB catcher → HBM axiResetSync 三个 CLR | X27Y57 → X9Y57，同 SLR；两段扇出2/3 | −0.513ns |
| deglitched reset → DUT catcher 副本 CLR | X119Y156 → X123Y266，跨 SLR；扇出104 | −0.117ns |

布线延迟占比高并不自动等于几何距离长。必须结合最小延迟/removal、时钟偏斜和
实际布局判断；不能直接缩短路径而不检查 removal。独立只读诊断报告保留在
`/tmp/met1-reset-diagnose-20261202-01`。合并 min 报告的200条上限主要覆盖
Wrangler 路径，不能据此代替 HBM 三个端点的独立检查。
定向报告 `/tmp/met1-hbm-reset-only-01` 已确认这三个端点的 removal 最差
为 +0.246ns（Slow；数据2.293ns），Fast为 +0.351ns；与Wrangler的 +0.026ns
不是同一条路径。Recovery仍为 −0.513ns。

## 最小候选

原脚本仅标注 XDMA catcher。新脚本先验证 DUT/APB/XDMA 三条链各3个 FDCE、
接收时钟、C/CLR/CE 共网、2→1→0连接和常量输入，并对综合已生成的末级副本
逐个验证 INIT/C/CLR/CE/D 与原末级等价，再统一标记 ASYNC_REG。
验证失败时不写属性。没有修改逻辑、延迟、时钟或时序例外。

`verify_reset_annotation.tcl` 在实际 post_synth DCP 上检查修改前后单元数、
精确连接和 timing XDC 命令保持不变。这只能验证属性修改边界；是否改善时序必须
由新的完整综合、布局布线证明，不能把属性验证当作物理通过。

## 启动回归

本轮复用已接受且哈希核验的生成 RTL，独立重新编译执行以下回归：

| 回归 | 结果 | 独立输出 |
|---|---|---|
| HBM startup | PASS，27 scenarios / 36,315 checks | `/tmp/fsa-generated-hbm-startup.nDVObw` |
| ResetWrangler | PASS，6 episodes / 901,090 checks | `/tmp/fsa-generated-reset-wrangler.LY8zeE` |
| PCIe reset qualification | PASS，4 episodes / 55,134 checks | `/tmp/fsa-generated-pcie-reset.0kJ7SY` |

覆盖停钟、复位重叠、中断释放、冷启动恢复等数字行为；不是亚稳态或板级恢复证明。
本轮仅修改 post-synthesis 属性，因此复用相同 elaboration 是有意的物理 A/B；
新的实现仍从供应商 IP、综合、布局和布线开始，不复用旧 routed DCP。

## 并行任务与评价边界

- [P1主机测量](p1-host-measurement.md)：9项离线测试通过；原 MET1 client 的30项测试也通过。
  记录原轮询读数、真实 sleep 次数和外层总计时，未进行新板测。
- [P2/P3接口与验收合同](p2-p3-experiment-contract.md)：批量 descriptor、KV驻留、
  feature交错、提前倒数和GQA分别验收，不能混报收益。
- 比较表须同时保留源码/bit、精度、形状、频率、资源、冷/热、完整计时边界；
  模型指标包括模型名、输入/输出token、TTFT、decode tokens/s、含prefill tokens/s。
- 主机 wait 不等于设备算术时间；设备各阶段可重叠，不能简单相加。
- P0通过前没有新板级 bubble、吞吐或加速比；新镜像必须经过用户烧录确认后再测量。

[P3周期调度模型](../../prototypes/standard_attention/experiments/README.md)已通过5项测试；
它只分析理想端口下的feature交错，不是RTL实现或新性能数据。原MET1 feedback分类
只包含phase1/2，不能拿模型中所有未发射周期代替这个计数器。

## 属性验收与运行记录

实际综合网表验证通过：9个原始级 + 6个DUT末级综合副本，共15个FDCE。
[原始结果与前后时序约束](evidence/met1-reset-annotation-20261202/result.txt)已归档。
独立重新打开的 post_synth DCP 没有激活DUT/APB主时钟对象，不能把它当作完整时序检查。
注解脚本以精确PLL/XDMA输出pin与C pin的全层级net-segments相等验证实体连接；
若时钟对象已激活，仍强制名字匹配。新的routed审查则必须9级全部具有正确实际clock，
不允许缺失。这个阶段区别没有添加任何时序约束，也没有改变复位逻辑。

冻结完整实现：`/tmp/fsa-nm37-standard-implementation.QhXNqj`；驱动记录
`/tmp/fsa-frozen-implementation-launch.itco5zy7`，冻结于提交`25b3187e`。
此run保留更严格的活动clock检查，尚未修改其输入。若当前综合上下文不能提供clock，
它会明确失败，不能换掉冻结脚本继续冒充同一运行。当前尚未完成物理验收或导出。

PV独立RTL实验已经完成，详见[原始结果](evidence/pv-feature-interleave-20261202/controlled-cycles.csv)。
同输入、always-valid/ready、BEGIN到末输出握手（包含首尾）的周期为：

| dv | 原PV | 1上下文候选 | 4上下文候选 |
|---|---:|---:|---:|
| 16 | 1425 | 1441 | 421 |
| 64 | 5649 | 5713 | 1633 |
| 128 | 11281 | 11409 | 3249 |

fresh/continuation均一致，随机背压和故障测试另行保留。原版/N1/N4在100个合法tile、
42752个输出word上各自通过独立oracle逐字比较。N4确有相邻拍MAC发射。
候选尚未加入MET1，也没有整核、板测或模型加速结论；需要资源/端口和最终PnR验收。

同一交互网表在真实约束激活后，`audit_reset_domains.tcl`已实际通过9级+6副本
的强时钟/ASYNC_REG检查；未新建或放宽时钟约束。诊断完整日志已归档。

## 自动导出已排队（尚非导出成功）

导出工具提交`78c5ebef`，5项mock门禁测试通过。针对QhXNqj的收尾进程已经启动，
最多等待6小时；实现exit0且冻结输入全部校验后，重新检查150MHz setup/hold/pulse、DRC
和复位域/ASYNC属性再生成bit。等待前已经冻结所有Tcl、工具副本与提交信息。

目标目录：`/home/zhangsi/tmp/FSA-m1/sa01-device-metrics-bits-20261202-attempt01`。
只有目录中的`experiment.json`状态为`exported`且`SHA256SUMS`通过，才代表导出成功。
只有`launch.json`或等待进程存在不代表已有bit。失败保留`error.log`，不发布成功manifest。
日志：`/tmp/met1-export-20261202-attempt01.log`。不会自动烧录，也未做新板测。

## 完整实现通过与导出脚本修正

QhXNqj于2026-12-02 04:27 UTC完成，exit=0。WNS +0.020ns、WHS +0.010ns，
setup/hold/pulse失败数均0；553850条可布线网络全部完成，route errors=0。
整板387071 LUT、138179 FF、514 DSP、60 RAMB36。原始报告归档于
[evidence/met1-routed-20261202](evidence/met1-routed-20261202)。

首次export attempt01在reset审查失败，未生成bit。实际网表查询发现
`sync_0_reg_rep__3_bufg_place`类型为BUFGCE，但IS_SEQUENTIAL也为1，
原审查把它误认为额外FDCE副本。15个FDCE的type/INIT/ASYNC及叶级输入驱动
已读取；6个末级副本C/CLR/CE/D与原末级一致。修正审查将BUFGCE单独验证
（精确命名、FDCE Q输入、VCC使能、无反相），同时加强FDCE输入驱动检查。
不修改DCP、RTL或时序约束；attempt01全部保留。attempt02将重新执行实际检查后导出。

后续attempt02/03仍被新增的反相检查拒绝：错误地查询cell上的
`IS_I_INVERTED`/`IS_CE_INVERTED`，实际属性为空，不能当成零。
交互式读取完整property后确认，routed单元反相状态位于I/CE pin的
`IS_INVERTED`，两者均为0；CE_TYPE=ASYNC。已按此修正，不接受缺失值。
实际DCP重跑审查通过9原始级+6末级副本+1无反相常开BUFGCE，日志见
[完整property与审查](evidence/met1-routed-20261202/buffer-properties-and-audit.txt)。
最终审查修复提交2772c23d；前三次导出目录保留。attempt04使用已验证脚本。

## 最终导出成功（2026-12-02 07:27 UTC）

attempt04：Vivado与外层exporter exit均0，`write_bitstream completed successfully`，
`experiment.json.status=exported`，全部SHA256SUMS校验通过。

```text
/home/zhangsi/tmp/FSA-m1/sa01-device-metrics-bits-20261202-attempt04/
  STANDARD-ATTENTION-A150-APB100-MET1_EXPERIMENTAL.bit
```

- bit大小：84989293 bytes。
- bit SHA256：`ce353cec88df2df326d869981120b474395e21887e59458ab01436fc115a7bd3`。
- DCP SHA256：`c206c6b8bd3b1c9e9ce3e94cb8e742cebc330b03e19e3cab432a3fcb266f196c`，导出前后不变。
- 117项冻结输入校验通过。硬件来源55f13764、实现驱动25b3187e、导出工具2772c23d，完整值在manifest。
- 9级+6副本+1缓冲的真实复位审查通过；未新增时序例外。
- 写bit阶段0 Critical Warnings、0 Errors；常规warning/advisory仍在日志。
- 仅实验板测使用，完整CDC发布审查未由export关闭；未push、未烧录、没有新板测结果。
- MET1用于后续PCIe/主机供给、访存、反馈、背压画像；PV交错候选尚未集成。

[成功清单](evidence/met1-routed-20261202/export-experiment.json)及
[实际导出日志](evidence/met1-routed-20261202/export-vivado.txt)已归档。
归档SHA256SUMS引用的是原导出目录文件名，应在原导出目录运行校验。
