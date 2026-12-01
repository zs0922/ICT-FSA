# Attention 架构相关工作精读记录

日期：2026-12-01。阅读对象为六篇一手全文中与算术、融合、存储、调度、评价方法直接相关的章节，并选择性核对上游代码和artifact配置。本记录是研究边界分析，不是论文artifact复现报告。PDF页码从1开始；PLENA含机构封面，PDF页码比正文页码大1。

## 1. SystolicAttention / FSA

来源：[arXiv v4 PDF](https://arxiv.org/pdf/2507.11331v4)，2025-12-08；[MICRO 2026议程](https://www.microarch.org/micro59/program/)。venue依据议程，不能用预印本占位页眉，也不假定v4与最终出版稿完全一致。

精读定位：§3，PDF pp4–6：MAC复用、CMP/PWL、双向流与迭代内重叠。§4–5，pp6–9：scratchpad/accumulator、异步操作及编程。§6.1，pp9–10：128×128、d128、单head、非causal、2048–16384序列，FSA性能为RTL仿真。§6.2.3，p11：模型精度是CUDA替换exp近似。§6.3，p11：ASIC阵列综合排除SRAM/DMA。**三个证据层次不能合成“FPGA整模型实测”。**

我们的比较问题：SA01分离PV/softmax，与原融合路线不同。应测语义扩展导致的状态/流量/吞吐代价，而不是把当前慢直接归因于原方法。v4只评d128并不能证明理论只能d=N。

待澄清：摘要与§6.1末段的AWS/TPU倍率对应顺序有差异；面积比例需核分母。本阶段不采用这些headline数字作横向比较。

## 2. FuseMax

来源：[arXiv v3 PDF](https://arxiv.org/pdf/2406.10491v3)，2024-10-31；[MICRO 2024议程](https://microarch.org/micro57/program/)。

精读定位：§III–IV，PDF pp4–9：以Einsum依赖分析遍历次数与存活数据量；§V，pp9–11：1-pass、2D/1D阵列、epoch内外交错；§VI，pp11–14：Timeloop/Accelergy、45nm、batch64、encoder-style，包含16×16至512×512的Pareto。完整模型结果也是估计，不能称板测。

对我们最重要的是方法：先明确状态寿命/访问次数，再设计映射。小阵列、跨tile交错及有界中间状态本身已有先例；已读评估未建立我们的batch1增量decode结论，但不代表其方法不能扩展。

已静态核对[固定artifact](https://github.com/FPSG-UIUC/micro24-fusemax-artifact/tree/f543beb9f53eaf6a6e1caacb78788d38c93a1c9a)：实际2D配置的RF/算术为16bit，不能用通用模板默认值代替，也不能直接对比SA01的FP32状态成本。下一步若改成我们的数值/形状，应明确是新的模型扩展而非复现原结果。

## 3. FlashInfer

来源：MLSys 2025 [正式主文](https://proceedings.mlsys.org/paper_files/paper/2025/file/dbf02b21d77409a2db30e56866a8ab3a-Paper-Conference.pdf)与[正式补充材料](https://proceedings.mlsys.org/paper_files/paper/2025/file/dbf02b21d77409a2db30e56866a8ab3a-Supplemental-Conference.pdf)，不混用arXiv v1页码。

主文§3.1–3.3，PDF pp4–7：异构KV布局、资源约束选tile、CPU规划/跨层复用、确定性归约与persistent执行；§4，pp8–10为GPU kernel及集成serving测量。Supplement A，p1明确同KV组的Q head并入query维度以共享载入；D，p2解释workspace；G.4，pp3–4说明集成中Python开销与部分退化。

这直接覆盖“GQA拼接”“持久任务”“按形状选tile”等宽泛想法。应把它们做成强基线。我们若改变归约次序，还须区分数学等价、数值容差、确定性和逐bit相同，不能由token一致推出全部相同。

进一步精读问题：哪些布局/共享关系决定可合并的工作？在我们的端口和反馈延迟约束下，已有规则何时失效？目前没有证据证明FlashInfer未考虑某个我们关心的约束。

## 4. PLENA

来源：[ISCA 2026作者接收稿](https://www.pure.ed.ac.uk/ws/portalfiles/portal/686985736/WuetalISCA2026CombatingtheMemoryWalls.pdf)，DOI `10.1109/ISCA66397.2026.00023`。

精读定位：§III-A–F，PDF pp5–7：扁平阵列、多head子阵列、部分和归约、HBM预取及persistent tile融合；§III-G，p8：事务/解析模型对RTL参考校准；§V-A，p10：预测7nm综合；§V-E，pp13–14：系统吞吐来自解析模拟。精度、容量、乘法器匹配及batch条件影响结论，不能当作FPGA端到端实测。

这是直接架构参照：仅提出扁平化、多个head并行或常驻循环，区别不够。应明确与它不同的状态/端口/映射约束，并在同等预算下比较。真板证据能增强可信度，但不能替代机制创新。

下一步应核其配置/重实现边界，不把其内部SystolicAttention对照当作原作者完整FPGA发布物，也不把作者现态硬件文档的默认格式当成论文评估精度。

## 5. FlightLLM

来源：[FPGA 2024，arXiv v2 PDF](https://arxiv.org/pdf/2401.03868v2)。

精读定位：§3，PDF pp4–5：可配置DSP链及MM/MV映射；§4，pp5–7：decode中间激活跨层留片上，权重/KV仍在HBM；§5，pp7–8：粗粒度指令与长度区间复用；§6，pp8–10：压缩模型、U280实板与VHK158模拟的区别。

“always-on-chip”必须写清对象，不能解释成全部KV永驻片上。它加速压缩完整模型，而SA01只卸载attention，两者精度、执行边界及资源都不同。对我们可迁移的思想是减少中间回写和选择并行维度；不能靠更换板型重新主张这些方法。

进一步核验时应先统一驻留寿命、精度/稀疏性与模型边界，再比较；若保持本项目的密集attention语义，则不把剪枝收益计入架构收益。

## 6. NeuPIMs

来源：[ASPLOS 2024，arXiv v3 PDF](https://arxiv.org/pdf/2403.00579v3)，DOI `10.1145/3620666.3651380`。不沿用v2的模拟器或倍率。

精读定位：§4–5，PDF pp5–7：NPU承担GEMM/softmax、PIM承担attention GEMV，双row buffer与复合命令；§6，pp7–9：独立head/子batch交错和负载均衡；§8，pp10–12：ONNXim+DRAMsim3模拟，GPU参考实测。小batch拆分存在退化。

它提示我们先识别独立工作和真实资源冲突，再做交错；单请求不能无条件获得跨请求调度收益。PIM器件内部的访问机制不等同于FPGA外接普通HBM或软件双缓冲。未从所读正文确认其明确数值精度/误差合同，不能自行填成与SA01相同。

## 7. 阅读后应保留的比较协议

论文机制、公开代码、论文测量和我们复现实验是四类不同证据。以上六篇尚未在本机重跑artifact。先比较：算术/近似与mask语义、有效工作量、状态容量/端口、驻留层级和寿命、调度粒度、加速范围、实测/模拟类型；再决定哪些性能可对齐。

候选新机制须超过常规同组GQA合并、合理tile、KV生命周期管理、粗粒度执行及简单交错方案。观察到当前实现慢，是研究入口，不是现有架构都存在同一问题的证据。

后续检索还需覆盖更细粒度的状态重排、依赖流水、paged/decode attention与量化方案；本次六篇精读不是穷尽新颖性检索，也没有确认任何“首次”。
