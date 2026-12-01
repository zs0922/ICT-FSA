# 分析与结论

## 主要发现

六组当前源码的 engine.py 和 main.py 完全相同。original、A70-P3使用旧MMIO，original+MMIO、A100、A120、A150使用完全相同的新MMIO。original+MMIO的git改动仅xdma_mmio.py。运行时源码没有全部封存，以上为本次采集的源码与历史记录共同提供的证据。

seq1024：original为779.097ms，original+MMIO为18.204ms，约42.80倍。支持旧流程主要受主机指令投递开销限制的判断。两组不在同一天且只有单次记录，实际烧录身份也没有硬件读回，不能当作严格受控重复实验。

A100/A120/A150 seq1024为18.45–18.54ms，相互差异不足0.5%，没有看到随频率成比例降低的执行窗口。不能把约42倍加速归给RTL提频，也不能由此认定提频无价值。A70-P3约比original快1.05倍，但旧MMIO占主导，单次差异不足以隔离RTL贡献。

A100/A120/A150 seq1024的active周期为820098/830771/834048，按频率折合8.201/6.923/5.560ms；该窗口随提频缩短，但不是独立纯计算时间。各组seq1024原始指令数都是70529。大输入序列翻倍，矩阵块数与指令数接近4倍，新MMIO组耗时也接近4倍。

## 指标口径

核对AXI4FSA.scala（8cc6b425和9b8911f4）：
- execTime：state=s_active时累加。
- mxBubble：active且首条矩阵指令已经发出后，fsa.io.inst.ready && !fsa.io.inst.valid时累加。
- mxActive：fsa.io.busy时累加。
- dmaActive：DMA active时累加。

mxBubble不是所有PE都空闲的周期，也不是PE利用率的补数。流水正在忙的同时可以接收下一条指令，所以busy与bubble可能重叠，不能将二者相加分解总执行时间。

engine.execute先写输入，再激活硬件，然后从主机投递指令。因此execTime包含指令投递造成的等待，不包含激活前的输入传输及结束后的输出回读。矩阵指令缺失还可能由依赖/信号量阻塞造成，现有计数器不能区分主机供给不足与依赖阻塞。

A100/A120/A150 seq1024的host_execute分别为346.797/352.188/362.170ms，远大于18.5ms硬件窗口。其范围包括指令序列整理、输入传输、调试文件写入、投递、轮询及输出读取等；不包括后面的PyEasyFloat/Torch参考计算。需逐段计时才能归因，不应将其全部称为PCIe传输时间。

## 数值正确性与可信边界

- 39次运行均有完成日志和完整误差指标；CSV中的执行周期与对应console日志一致，bubble公式已复算。
- A100/A120/A150共18次result.json记录对PyEasyFloat逐位一致；检查了运行脚本，确实执行float32的uint32视图比较。本次未下载npy重新执行比较。
- original/original+MMIO/A70-P3共21次只有误差统计，没有逐位断言，不能由相同统计值推断逐位一致。
- 同seq各版本误差在日志显示精度下相同。seq1024 RelErr约0.000214513，MaxErr约0.01641354；PyEasyFloat也有同样误差，不能单凭此MaxErr认定硬件错误。
- GUI烧录身份依赖操作人确认，无硬件身份读回；A100/A120/A150有bit哈希记录。A70目录未采集到experiment.json，只有配套配置与源码commit，制品溯源较弱。
- original+MMIO沿用original配置，建议补充实际烧录bit记录，以强化仅改变软件的证据。
- 本次只分析provenance.json列出的六个目录，没有混入历史只切换环境变量而未重新烧录的A100/A110结果。
- 每个seq只有一次；A70 seq16比seq32更慢、original+MMIO seq16也比seq32慢，提示首次运行/主机调度等噪声，不能对小样本排序作稳健结论。
- 未重新验收资源、布局布线、CDC及实际bit哈希；本记录是板测结果分析，不是整板时序验收。

## 建议的下一轮测试

1. 在已烧录A70-P3的情况下，用独立Python源码副本仅替换MMIO，保持bit/config/输入不变，补齐A70-P3+MMIO组。
2. 所有版本统一新MMIO与相同测试脚本，先预热，再对每个seq至少5次，保存中位数与范围。
3. original/A70也保存Q/K/V、actual和参考数组并逐位对比；每次烧录保存bit/config哈希及操作记录。
4. 软件分别计时输入DMA、指令准备、指令投递、完成等待、输出DMA。
5. 后续RTL增加原始指令队列空、矩阵队列空、依赖等待等计数器，进一步分辨约18ms的平台期来源；本次不修改RTL。
