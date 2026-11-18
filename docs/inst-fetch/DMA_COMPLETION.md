# DMA完成边界与批量上传后端：本阶段验收记录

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
