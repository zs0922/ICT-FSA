# DMA完成边界与批量上传后端：本阶段验收记录

**2026-11-19 更新：routed DCP 已生成，但整板 max 时序失败，独立 bitstream 导出已停止，尚无新 `.bit`。下文“运行中”为上次阶段快照。**

2026-11-19。分支 `codex/a150-inst-fetch`，RTL/生成器来源 `9fe362b1`。
源码与原A150、旧bit、历史构建和板测结果保持独立；未push，未连接/烧录板卡。

## 修改

1. store的accRAM读取与AXI写完成分别计数。收到各burst的B响应后才允许
   DMA退休/释放信号量，fence不会把“已读出accRAM”当作“已写入HBM”。
   正确处理零repeat分片、队列指针回绕、并发请求与释放背压。PE流水不变。
2. 新增`FetchBackend`：复用设备/MMIO与计划缓存，预留内存末尾4MiB为指令区，
   检查张量范围，先上传张量和指令，再提交/读回描述符并启动。
   检查错误、完成状态、emitted/rawInst、短传输、超时；I/O失败后session不可继续。
3. 输出store安全fence保留，缓存key与旧调度分开。同一新bit可用原生MMIO与
   fetch做公平对比，两种模式用相同指令和输入。旧A150导出不能冒充新实验bit。
4. 提供独立P&R驱动、时序资源比较脚本、包含上传耗时的板测入口。
   板测入口不会自动烧录、复位或回退到CPU。

## 已通过的验证

产物：`/home/zhangsi/tmp/FSA-m1/inst-fetch-completion03`。
JAR SHA256：`ee76602f0c94585c9734b0324ffe0b276c3fd9a88d4f303b5c6ca326b812f9d1`。
完整原始路径、哈希及计数见[证据](completion-evidence.json)。

- store专项：22次请求，含两条同时在途、零repeat、AW/W背压、延迟B响应、
  信号量释放背压与指针回绕。旧JAR反向测试在零repeat/重复读检查失败，保留日志。
- fetch专项：12次任务，共72,058个顺序指令字；含背压、4KB边界、描述符及响应错误。
- 软件：原后端26项回归、新后端12项mock测试通过；mock不代表真实XDMA验证。
- 系统：16×16，MMIO/fetch各跑seq16/32/64三连任务和seq1024单任务。
  共20次正常完成；8个case的最后一次输出与PyEasyFloat逐位相同。
  三连任务不复位，但未逐次抓取中间两次输出；不宣称20次数值都独立比对。

|seq|MMIO执行周期|Fetch执行周期|MMIO matrix bubble|Fetch matrix bubble|
|---:|---:|---:|---:|---:|
|16|448|326|114|41|
|32|1190|951|333|138|
|64|3,799|3,103|1,092|440|
|1024|776,757|568,482|220,070|11,839|

seq1024模拟执行窗口下降约26.8%（约1.37倍），bubble计数下降约94.6%。
两种模式均为70,593个指令字，采用相同安全调度。fetch用ELF预装指令，
**这些数字不包含上传，不是板上加速或CPU端到端对比**。相对未等待B响应的旧
fetch候选568,290拍，新候选多192拍；这是完成边界更严格的代价。

## 当前物理状态与下一步

完整Vivado布局布线已启动，使用150MHz DUT/100MHz APB、相同A150板级约束和
复位复制流程，新生成RTL/IP且不复用旧DCP。运行日志：
`/home/zhangsi/tmp/FSA-m1/inst-fetch-completion03/implementation/vivado.log`。
退出码将写入同目录`exit-code.txt`。本文记录时尚未完成，不能宣称150MHz已通过。

完成后查看新`board/.../obj/report/timing.txt`、`utilization.txt`、`audit/`，执行：

```bash
python3 scripts/inst-fetch/compare_physical.py \
  --baseline /原A150构建/obj --candidate /本次构建/board/顶层目录/obj \
  --out /全新对照目录
```

参考本地原A150 routed结果的整板WNS/WHS为+0.047/+0.010ns，
LUT 364,525、FF 140,546、RAMB36 60、DSP 288；它是历史参考，不是新候选结果。
新候选应按实际报告比较全板setup/hold/pulse-width、资源和新增关键路径。
之后才决定是否保留与导出实验bit；实际板测须由操作者烧录确认新SHA。

板测必须同时报告输入DMA、指令校验/上传、descriptor提交、等待、输出DMA、
整次backend耗时。旧A150上的native MMIO结果不能直接当作新bit上同频同调度的对照。
TSI内存上传ACK问题仍未解决；仿真预装和真实XDMA上传是两条不同验证路径。


## routed DCP复查与导出结果（2026-11-19）

原实现日志停在`report_exceptions`，没有退出码，也没有最后的全板时序验收记录；
未发现其Vivado仍在运行。不能将routed DCP存在当作完整实现验收通过。

本次从原DCP独立打开复查，未重新综合/布局布线，也未修改旧DCP。
DUT setup +0.015ns、hold +0.010ns；原route最终整板WNS -0.492ns、TNS -2.887ns。
独立导出的`check_timing.tcl`确认`Global max timing failed`，退出码1，尚未执行
`write_bitstream`，因此没有生成新bit或成功manifest。

- 原DCP SHA256：`54563c94f34376a21980be5f7d8f23e1252b2f5cc74f301e19fae9b9439aa38e`
- 导出失败日志：`/home/zhangsi/tmp/FSA-m1/inst-fetch-export01-driver/export.log`
- 退出码：同目录`exit-code.txt`
- 独立路径报告目录：`/home/zhangsi/tmp/FSA-m1/inst-fetch-reaudit01`

下一步须根据整板违例路径处理时序，并重新检查全板setup/hold/pulse-width。
现有仿真功能通过与DUT域通过仍成立，但不表示新设计整板150MHz通过。
未绕过时序检查，未导出失败时序bit，未烧录、未push。

独立报告确认整板WNS -0.492ns、TNS -2.887ns、6个失败端点；
WHS +0.009ns、THS 0、WPWS 0。最差路径为Recovery（异步复位释放恢复时间检查）：
`pcieResetControl/releaseSync/sync_reg[2]/C`（sys_clock，10ns）至
`pcie/blackbox/inst/pcie4c_ip_i/inst/as_mac_in_detect_ff1_reg/PRE`
（pipe_clk，4ns）。Requirement 2.000ns，数据路径2.339ns，
其中逻辑0.204ns、布线2.135ns（91.278%），1级LUT4。
详见独立目录`global_max.rpt`与`timing.txt`。这不是FSA算术路径违例；
需要核对PCIe复位跨时钟释放结构及其约束语义，不能仅通过增加false path消除报告。

## PCIe复位旁路修复候选（2026-11-19，待重新验收）

六个失败端点均从`pcieResetControl/releaseSync/sync_reg[2]`出发，最差为
PCIe内部`as_mac_in_detect_ff1_reg/PRE`的recovery检查。原输出为
`qualificationResetN && released`：qualificationResetN在三个同步边沿后
升高，而released必须再等10000拍才升高。前者因此不是实际的正常释放事件，
但组合AND将它直接带到了PCIe复位端点，形成短预算的跨域复位旁路。

候选让`pcieResetN := released`。released仍由`!qualificationResetN`
异步清零，故不依赖monitorClock即可断言复位；正常释放仍需原来的3+10000拍。
这改变的是复位输出逻辑，不改变PE、算术流水、AXI取指或软件指令语义。
没有增加false path、异步clock group或放宽时钟周期。物理审计同步改为要求
XDMA复位的寄存器来源只有released（并保留外层POR），避免审计接受旧旁路。
实际断言传播包含寄存器异步清零延迟，不能将数字仿真解释为模拟时序证明。

新输出目录：`/home/zhangsi/tmp/FSA-m1/inst-fetch-resetfix01`。
原失败目录`inst-fetch-completion03`保持不动。验证顺序为：

1. 新编译生成器JAR；从该JAR发射生产HBM/PCIe启动测试模块。
2. 执行8组独立时钟场景、停钟复位、掉锁、PERST和完整重新资格计数测试。
3. 重跑store completion、AXI取指单元、16×16 MMIO/fetch系统仿真，
   短序列各连续三次，seq1024各一次，并比较PyEasyFloat。
4. 新发射板级RTL、综合及完整布局布线；同时检查整板与DUT时序及复位结构。
5. 只有整板max/min/pulse-width通过才导出实验bit；不自动烧录或push。

新增`verify_startup.py`示例（沿用README的环境变量）：

```bash
python3 scripts/inst-fetch/verify_startup.py \
  --jar "$IFETCH_OUT/generator.jar" --scalac "$SCALAC_JAR" \
  --plugin "$CHISEL_PLUGIN_JAR" --out "$IFETCH_OUT/startup"
```

`implement.py`现在要求该启动回归与当前JAR哈希相符。此节记录候选与验收流程，
不代表功能或时序已通过；以该目录实际日志、结果JSON和实现退出码为准。

## 布局阶段复位副本审计修正（2026-11-19）

`inst-fetch-resetfix01` 在 post_place 后的 `reset_audit::snapshot` 停止，
实现退出码1，尚未进入 route；没有导出 bit。原因是 Vivado 物理优化复制了
`wrangler/deglitched_deglitch/reg_0_reg`，部分 reset catcher 的 CLR 来源成为
`reg_0_reg_replica/Q`。旧审计按驱动引脚名字完全相同判断，拒绝该副本。

打开实际 `post_place.dcp` 后确认两个源均为 FDPE、INIT=1，C/CE/D/PRE
分别来自同一 `harnessSysPLL/inst/clkout2_buf/O`、deglitch VCC、
`wrangler/debounced_debounce/reg_0_i_1__2/O` 和 `pcie/reg_0_i_2__2/O`。
原始属性、连接和检查日志保存在 `reset-replica-review01`，旧 DCP 未改写。

修正仅接受这个 deglitch 寄存器的已识别副本，并逐项比较 primitive、INIT、
反相属性、全部输入的唯一驱动及 ASYNC_REG/DONT_TOUCH；不按名称直接放行。
快照同时保存未经归一化的 CLR 来源与源寄存器签名；优化前后还比较规范源签名，
避免两边共同变化被遗漏。其他未知来源仍严格比较原引脚身份。
所有端点覆盖、recovery/removal、setup/hold 和脉宽检查保留；不新增时序例外。

测试入口：`tclsh scripts/inst-fetch/tests/reset_replica_audit.tcl`。
19项模拟网表 API 正反测试覆盖有效副本、INIT/primitive/属性改变、输入改变、
多驱动和未识别来源；它不替代真实 DCP 验证。

下一次完整实现输出为 `inst-fetch-resetfix02`。本次没有 RTL 改动，继续使用
resetfix01 的 JAR 和已通过的功能结果；`reused-evidence.json` 记录来源与哈希，
不得将其描述为再次执行功能仿真。板级 RTL 重新发射，IP/综合/布局布线重新执行。
实现输入还记录实现脚本所在 Git commit，与生成器来源 commit 分开。
整板物理验收与导出仍待实际结果，未 push、未烧录。

真实 DCP 回归已通过（`reset-replica-review01/validate.log`，退出码0）：
完整 reset snapshot 接受合法副本；在内存中将副本 INIT 从1改为0后拒绝，恢复后通过。
没有写回 DCP。精简证据见 `evidence/reset-replica/`。
读取属性列表改为每次签名查询一次，避免同一单元重复获取属性集合；比较项目不变。

## resetfix02 最终物理结果与导出

完整实现与独立DCP导出退出码均为0，`write_bitstream`完成。
整板WNS +0.015ns、WHS +0.010ns、WPWS 0，setup/hold/pulse-width失败端点均为0；
复位复制及HBM结构门禁通过。此结论不等于所有CDC/例外已完成逐项人工审查。
实际资源对照与带报告哈希的JSON见 `evidence/resetfix02/`。
相对历史A150，总LUT 364525→364077，FF 140546→141133，DSP288、RAMB36 60不变。
不能把总LUT减少448单独归因于取指单元；候选包含其他修复及重新综合优化。

实验bit位于 `/home/zhangsi/tmp/FSA-m1/inst-fetch-resetfix02-bits/`，
SHA256 `36a0f533f75204b6a7a82d5f9f081a0846e8d8c7700e25123464ccebee8c644f`。
生成器来源d90ed6ab，实现脚本来源7ecd07cd。板测进展见 `BOARD_TEST.md`。
