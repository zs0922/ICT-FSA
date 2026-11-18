# 取指实验验证记录（2026-11-18）

此实验尚未通过完整系统验收，不可作为已验证的加速版本，也未生成/烧录新bit。
旧A150 bit、软件后端分支和所有历史结果保留。

## 已有证据

- `inst-fetch-full04/generator.jar`：从本工作区完整编译的候选生成器。
- `inst-fetch-full04/unit/result.json`：随机背压、4KB边界、连续任务、非法描述符、
  AXI错误/RLAST测试通过；12个正常任务共72,058个指令字顺序一致。
- `inst-fetch-full06/sim4/mode0-seq{4,8,16}/result.json`：同一候选RTL的旧MMIO路径
  均与PyEasyFloat逐位一致。
- `inst-fetch-full06/board/`：16×16 NM37板级RTL和IP脚本生成成功；不是P&R或时序通过。

以上目录均在 `/home/zhangsi/tmp/FSA-m1/` 下，未覆盖旧产物。

## 定位到的问题与修正

1. 最终stop fence须等待取指完成且raw队列只剩这条fence，不能等队列为空，
   否则fence自身不能出队造成死锁。修复在`a9d5b59b`。
2. `inst-fetch-full06/sim4/mode1-seq4/test.log`超时。debug01进一步确认：
   TSI停在第一笔`0x8f000000`内存写的ACK等待（TSI状态8、len=7）。
   `write_chunk`只是向软件队列排入数据，“activated”打印不代表硬件已收到启动。
   新增读回同步；此TSI内存上传路径仍未闭环，不把它算作通过。
3. `inst-fetch-debug01/preload-seq4/test.log`：将指令预装入ELF后，触发原StoreQueue
   在BVALID无效时检查ID的断言。改为仅BVALID有效时检查；不删除有效响应错误检查。
4. 系统回归采用显式ELF预加载指令，只验证内存取指及计算，不验证主机上传或端到端时间。

## 待完成

- 系统级重复任务验证（单元级连续12任务已通过）。
- TSI内存写ACK问题分析；板上XDMA指令上传独立验证。
- 完整布局布线、150MHz实际时序与资源对照。
- 实验后端指令区分配、上传完成同步、状态检查与包含上传的分段计时。
- 经确认后人工烧录再测；当前没有新的板上加速比。

## 修复版验证

`inst-fetch-full07/generator.jar`完整重编译后（基于`a9d5b59b`工作树，
LSQ/TSI修复随后收入`0643325d`；构建时工作树修改记录保留在source-status.txt）：

- unit通过；正常任务12个，共72,058字，含随机背压及故障注入。
- sim4：两种模式的seq4、8、16均逐位一致。
- sim16：两种模式的seq16、32、64均逐位一致。
- board：16×16 NM37修复版RTL和IP脚本生成完成。
- seq1024长流回归结果见后续记录；此处不预先宣称通过。

独立分支保留旧MMIO入口；LSQ断言只在有效B响应时检查，避免读取无效周期ID。

生成器SHA256：`da955abdf9a875f14d30287e0b5bdafa2d1d5da4890106691c48bfe971df5d01`。
最终验证脚本在`inst-fetch-acceptance01`重新核验12个小规模用例，正确区分TSI逐字供指
和ELF预加载取指；输出目录独立，未覆盖早期日志。

PE和easyfloat算术源码相对`8c53680f`没有改动。新增逻辑限于供指、DMA读仲裁、
寄存器及诊断计数器；仍需新bit和完整时序验收，不能在旧bit上启用。

## seq1024发现的采集器问题（未以速度掩盖数值失败）

full07的MMIO seq1024通过逐位比较；fetch seq1024完成执行，但逐位比较失败：
546个元素不同，集中在奇数列。原始指令文件SHA一致，尚不能仅凭完成状态判定正确。
该次fetch的556,808周期和165 bubble属于**失败数值测试的诊断数据**，不能宣称性能通过。

检查AXI4WriteTracker发现：未接入WSTRB，窄写时也复制整条数据总线；地址未按总线对齐；
DPI的svGetBitArrElemVecVal写入32bit临时量，原代码却传入8bit数组元素地址，导致越界写。
现修正字节使能、地址对齐和临时变量，并统一64bit DPI地址声明。

`inst-fetch-full08/tracker/result.json`专项测试通过：高半字先写、低半字后写，
无效字节带毒值，最终仍得到`44332211ddccbbaa0000000055`，且不越过13字节dump边界。
这证明采集器修复有效，但仍需完整seq1024验证才能归因数值差异。

full08的sbt assembly成功且有JAR SHA；驱动收尾因执行期间编辑run.sh而读到旧文件偏移，
退出码2，日志保留。当前run.sh已通过bash -n；后续阶段显式使用已完成的JAR，
不伪造整阶段成功标记，也不把该收尾错误隐藏为无错误构建。
