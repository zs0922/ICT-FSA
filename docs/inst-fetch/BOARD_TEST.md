# 新取指 bit 首次板测状态

2026-11-19，151（zhangsi@10.128.157.151:2222），xdma0，BDF 0000:18:00.0。

已将提交7ecd07cd的主机侧源码快照及完整导出文件复制到独立目录：
`/home/zhangsi/ICT-FSA/ict-fsa-a150-ifetch-board-20261119-attempt01`。
复用旧Python环境中的第三方依赖，通过入口sys.path优先加载独立快照源码；
本次目录单独编译native MMIO库。没有修改旧源码/构建/结果，没有烧录或复位。

导出SHA256SUMS全部通过，设备映射和用户访问权限正确。试运行fetch seq16、repeat3时，
后端构造阶段读取0x50不是IF01，故退出码1；尚未上传张量、指令或提交计算，
没有数值/性能结果，也没有软件或MMIO回退。

独立只读检查：

|寄存器|返回|
|---|---|
|STATE 0x08|0x2|
|execTime 0x0c|0x256ffd|
|rawInst 0x1c|0x11381（70529）|
|mode 0x34|0|
|word count 0x40|0|
|fetch status 0x44|0|
|emitted 0x48|0|
|capability 0x50|**0，预期0x49463031**|

这些读取表明当前设备没有呈现新取指寄存器接口；不能仅凭导出文件存在确认板上版本，
也不能据此断言新RTL计算失败。先由操作者核对GUI实际烧录文件与器件，以及是否在
烧录后重启导致重新加载旧镜像。目标bit SHA256：
`36a0f533f75204b6a7a82d5f9f081a0846e8d8c7700e25123464ccebee8c644f`。

原始日志位于上述151目录的`smoke-fetch.log`、`smoke-fetch/identity.json`和
`register-readback.json`；本机备份`/home/zhangsi/tmp/FSA-m1/inst-fetch-board01-results`。
操作者确认正确烧录后，使用新的结果目录再次运行seq16，成功后才执行长序列配对测试。
