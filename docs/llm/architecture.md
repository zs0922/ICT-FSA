# Runtime 架构与计时

FsaBackend → runtime_scope → 原main.scaled_dot_product_attention → PersistentFPGA
→ 原MMIO队列写入与原ISA/Decoder。没有更改数值语义或硬件调度。

- 作用域临时安装新的全局配置/分配器，finally恢复原对象；kernel异常也清理上下文。
- 每个attention为临时板端内存布局，执行完成并复制numpy输出后才复用地址。
- 单进程串行使用；不支持外部代码同时调用legacy F.init/kernel。作用域锁拒绝重入。
- MMIO继承原FPGA初始化和寄存器定义；DMA描述符持久打开，每次明确lseek，包括地址0。
- 不使用Python mmap；继续使用原ctypes MMIO，避免改变队列写入行为。
- 短读/短写、异常状态、超时均抛错，当前设备会话poison，不静默回退。
- 对控制设备fd使用协作flock；旧程序不遵守该锁，必须人工保证无人并行访问。
- 操作者确认与文件校验是两个证据，文件正确不证明已加载。
- 不提供板端KV cache，不提供causal/padding mask或自回归生成。
- 第一版只接受16..1024的16倍数长度、d16、FP16连续有限输入。大数依然可能溢出，
  验证脚本会拒绝非有限输出；有限输入不是数值安全证明。

计时：
instruction_build_s（张量分配+kernel生成）；instruction_encode_s（指令转32bit字）；
input_dma_s；activate_s；instruction_submit_s；completion_wait_s；output_dma_s；
backend_s（完整API）；hardware_ms（execTime/150000）。

硬件执行与指令投递重叠；不要把hardware_ms与主机各阶段相加。
总后端时间还包含scope、状态查询、计数器读取、输出复制等。
主机正常路径不落盘，验证脚本明确保存数组，属于验证开销。

deadline在执行传输阶段开始，检查投递块间及完成轮询；不能抢占阻塞的驱动读写或MMIO
store。因此同时保留外部timeout；这也不能保证可中断内核不可中断睡眠状态。
端到端更强超时/恢复协议是后续工作，不宣称当前具备硬件自动恢复。

保留原legacy engine.execute行为，旧板测入口不受影响。新runtime重写执行组织以复用
句柄和计时，复用原MMIO、ISA和kernel；当前存在两种执行入口，后续可在板测验证后统一。

当前微型模型只使用本地确定性随机权重，不下载模型、不训练、不宣称语言能力。
非attention部分在CPU Torch FP32执行，Q/K/V明确量化为FP16，attention输出FP32。
软件参考与混合路径保持相同输入、权重和量化策略。

enq/deq计数器是设备累计值，不当作每次任务指令数；rawInst等执行计数以任务窗口读取。
成功运行manifest中的submitted_tasks表示成功写入启动寄存器的次数，不等于数值验证通过次数。
API的fpga_calls表示已完成并回读的调用；mock单元测试的调用计数不是板测证据。
