# 软件阶段验收记录：2026-11-18

以下保留软件阶段记录；后续已完成的真实FPGA验收见[板测报告](board-results.md)。

## 范围

固定基线1e07e6b09422435ce2914cbbb8a34bf793df708b；
最终执行代码a0d66d6d938faba5725ada88d9513622aa37de7f，运行时git dirty为空。
后续提交仅补充本报告/文档。未更改RTL、未烧录、未打开FPGA设备执行任务。

用户明确选择“尚未确认，先只做软件验证”。因此本轮没有FPGA attention通过、
没有FPGA实际参与模型的证据、没有新硬件性能结论，也没有自回归生成。
现有接口可供后续板测，但不能称为已验收的板级后端。

## 已完成

- 独立分支codex/a150-llm-backend，独立本地worktree及151源码克隆。
- 兼容性审计：固定d16/scale、无mask、整块长度、布局、全局分配器。
- 原有全局配置的临时作用域、异常清理；旧engine入口保持不变。
- 持久MMIO和DMA描述符、显式映射/文件校验、无调试落盘、阶段计时。
- 2层2头、head_dim16、随机权重非因果Transformer编码器的完整软件forward。
- 11项unit测试通过：参数拒绝、统一attention参考、交替长度生成、重复调用、
  配置/内核上下文恢复、缺少身份信息、设备忙、短DMA、deadline及poison处理。
  mock传输测试不构成FPGA测试。
- 8组attention形状，每组预热1次+正式5次，Torch/EasyFloat共80条正式记录。
- 模型两种软件路径各预热1次+正式5次，共10条正式记录，所有输出有限。
- 所有正式运行FPGA调用数0、回退数0。
- git diff --check和Python语法检查通过，RTL/板级目录diff为空。

## 环境与复现

151独立目录：
/home/zhangsi/ICT-FSA/ict-fsa-a150-llm-attempt01

Python3.13.17、NumPy2.2.5、Torch2.6.0+cu124，CPU运行；
OMP_NUM_THREADS=1，MKL_NUM_THREADS=1。
首次PyPI安装超时，保留results/environment-install.log；
镜像重试成功，记录results/environment-install-mirror.log。
最终运行使用新源码内的独立.venv，而不是历史A150解释器。
初轮使用旧解释器的结果单独保留为*-01，不混入最终性能表。

完整证据位于results/*-final/manifest.json及npy、metrics文件，
日志位于results/*-final.log；紧凑记录与SHA见[software-results.json](software-results.json)。

## 软件测量

同一模型、相同FP16量化输入、权重seed17、tokens0..15；
每次forward执行4次attention，软件路径不访问FPGA。

| 路径 | 模型时间中位数 | 最小 | 最大 |
|---|---:|---:|---:|
| PyEasyFloat | 274.600ms | 271.261ms | 277.692ms |
| CPU Torch FP32 attention | 1.810ms | 1.500ms | 2.350ms |

模型forward计时包含逐头trace复制，不包含事后的参考重算与文件保存。
PyEasyFloat是逐运算数值模型，其耗时不能作为“FPGA可获得加速比”的基准。

attention全部案例的PyEasyFloat/Torch最大绝对误差上界为8.7522e-5；
模型logits最大绝对误差为1.09568e-4。
PyEasyFloat软件路径与同一数值参考逐位一致是实现自一致检查，
不证明硬件符合PyEasyFloat。Torch仅测量误差，不标为通过浮点等价验收。

## 下一步板测前必须补齐

- 操作人确认当前加载固定A150 bit、无其他任务使用该卡。
- 本次只读映射：xdma1 → 0000:3b:00.0；xdma2 → 0000:18:00.0。
  映射可能再变，运行前重新检查；不能据此推断卡上加载版本。
- 历史A150导出bit/config SHA校验均OK；文件校验不证明实际加载身份。
- 当前设备节点root-only，sudo -n提示需要密码。后续由用户交互运行sudo，
  或提供适当设备权限；本轮未修改权限。
- 先attention（含正负输入、不等长及连续调用）逐位对照，再模型。
- 成功后模型预热+5次应为24次已完成FPGA调用、0回退。
- 记录硬件窗口、后端时间和模型时间，不复用历史362ms作为新后端性能。
- FPGA连续调用、超时恢复与数值范围仍需真机验收。

causal/padding功能仍不支持。如果后续目标变成真正的自回归LLM，
应另立语义/RTL阶段，不将本非因果分类模型称为文本生成。
