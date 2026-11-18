# A150/APB100 attention 兼容性审计

基线：1e07e6b09422435ce2914cbbb8a34bf793df708b。只改变Python，不改变RTL、PE流水或bitstream。

| 项目 | 代码证据及第一版支持边界 | 验证状态 |
|---|---|---|
| scale | arithmetic/Arithmetic.scala 的 attentionScale 为 log2(e)/sqrt(dk)；PE/Accumulator使用该常量，fa_ref.py 同样实现。d=16时对应标准scale=0.25，但常量舍入和exp2近似不等于精确Torch softmax | 代码确认；新后端有符号随机输入板测通过 |
| softmax | fa_ref.py 使用分块max、exp2、重缩放及归一化，不能再在主机重复乘scale | 代码确认 |
| causal | main.py kernel遍历所有KV块；指令接口没有逐元素attention mask | 第一版拒绝causal=True；不提供自回归生成 |
| padding | 没有padding mask；置零KV仍参与分母 | 拒绝任何mask，长度必须为16倍数，不自动padding |
| head dimension | main.py要求bc=d，kernel.py要求scratchpad末维为阵列行数；板级固定16x16 | 第一版严格d=16，拒绝其他值 |
| Q/KV长度 | main.py分别遍历Q块和KV块，理论支持不等长整块 | 16/32、32/16及等长16..256板测逐位通过 |
| 布局 | API Q/K/V均为二维C连续FP16；kernel将V转置存储；输出从[d,Sq]转回[Sq,d] | 软件与板测通过（见board-results.md） |
| 数值 | FP16输入、混合FP16/FP32舍入、exp2近似；NaN/Inf及极端溢出不保证 | API拒绝非有限输入；不能假定所有有限输入皆不溢出 |
| 多头/GQA | 独立头可串行调用，GQA可显式复用同一KV数组 | 微型模型2头串行FPGA验证通过；GQA映射尚未单独验收 |
| KV cache | 当前为调用内临时分配；无持久板端KV地址协议 | 不支持 |
| 全局分配器 | config.py init只允许一次，CompoundMemoryManger列表持续增长；原kernel装饰器异常不能清理上下文 | 新调用作用域恢复原全局状态；kernel异常用finally清理 |
| 连续调用 | 每次独立分配，返回复制后的numpy数组；设备句柄长期保留 | 48次attention及24次模型attention调用完成，无回退 |

第一版的模型是确定性随机权重、2层2头head_dim=16的非因果Transformer编码器，
包含embedding、位置编码、LayerNorm、QKV、attention、投影、MLP与分类头。
只验证模型计算链路，未训练，没有语言生成质量结论。不存在隐式软件回退。

未改RTL、未重新仿真。软件验证后，用户于2026-11-18确认A150加载及设备权限，
已完成本表覆盖输入的板测；极端输入、causal、持久KV和硬件故障恢复未验收。
板上版本依赖操作人确认，文件SHA不构成加载身份读回。
