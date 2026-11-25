# 标准 attention 与小型 LLM：实验集成交付审查

本轮要求的源码、软件/RTL验证、实验整板实现、实际模型集成、数值与性能证据和复现入口已整理。本结论限定于下面固定版本及测试域；不是生产发布、任意模型兼容或全模型加速承诺。无法执行的物理故障/复位步骤按要求明确记录，不伪造通过。所有任务已退出；未push、未自动烧录，旧结果保留。

## 逐项证据

| 要求 | 已核验的证据 | 结论与边界 |
|---|---|---|
| 独立标准attention后端 | 持久XDMA transport、SA01 MMIO、显式输入/掩码/scale/dimension检查、GQA与模型cache衔接；[契约与板测](board-results-151.md) | d16/d64/d128、有因果位置和尾块的已测域通过；FP16 Q/K、FP32 V及FTZ策略明确。padding、任意additive mask/sliding-window等不支持场景拒绝，不隐藏回退 |
| 异常与复位验证 | [覆盖图](exception-reset-coverage.md)、当前PV单元121次reset、generated startup119次阻断检查、core错误响应、10个真实POSIX SIGINT仿真transport子进程 | 数字/软件边界通过；实际在途DMA取消、SIGBUS/掉电、板级reset/retrain未执行。关闭进程不证明物理静止，故障后禁止自动重试或工作区复用 |
| 整板实现 | [实际DCP CDC/约束审查](bank-swap-cdc-review.md)、[导出证据](evidence/pv-bank-swap-bitstream-export/qualification.json) | DUT150/APB100；全局setup +0.012ns、hold +0.010ns、pulse无失败；14个bus-skew约束通过。30个未约束HBM READY端点来自未使用接口；vendor reset/CDC假设保留，不宣称生产CDC关闭 |
| 软件及FPGA模型集成 | 固定Qwen3-0.6B、DeepSeek-R1-Distill-Qwen-1.5B及用户提供的Llama-3.2-1B-Instruct；[模型板测](board-results-151.md)、[Llama](llama-instruct-acceptance.md) | 实际FPGA attention结果返回模型层；QKV投影、RoPE、MLP、LM head/cache在主机。Instruct替代是单独模型身份，未称原base权重已验证 |
| 数值证据 | 两模型六组长上下文、八组多提示词；[Llama五组成对扩展](llama-extension-results.md)；[EOS实测](evidence/llama-eos-fpga-pair01/comparison.json) | 已测token一致、对应full/prefix logits逐位相同；Llama1024最大CPU/FPGA logit误差0.00631022。EOS聊天两模式45输入、8输出、128调用，在EOT停止，最大误差0.01172972。有限轨迹不代表广泛语言质量 |
| 性能证据 | [六组基线与准备优化](prepared-gqa-acceptance.md)、[四组prefix重复比较](prefix-performance-acceptance.md)、[Llama重复比较](llama-instruct-performance.md) | 冷启动、3组warmup、10组测量/backend，原始样本保留；TTFT/ITL/TPOT/请求延迟/tokens/s有计时边界。FPGA端到端仍慢于CPU，无硬件周期/bubble证据，不把polling时间当纯硬件时间 |
| 可复现交付 | [源码到bit](source-reproduction.md)、[Qwen/DeepSeek板测](pretrained-board-runner.md)、[Llama复现](llama-instruct-reproduction.md)、[EOS与独立审计命令](standard-generate-review.md) | 硬件/host/audit工具分别固定；本地commit须用本地clone或Git bundle转移。网络依赖下载可用性未在每台新机重新认证 |
| 本地提交与保留 | 分离冻结runtime、fresh结果目录、Git证据、[归档完整性](evidence/final-delivery-integrity01/review.json) | 本轮检查101份manifest、714个归档文件内容及Git跟踪。未push、未自动program/reset；历史export阶段board_tested=false文件保留原意，后续板测证据另列 |

## 固定版本与复现入口

- 硬件源码：`fa8d586c533398c2ed31a66bf5ef022d1d6d5975`；独立干净JAR构建记录：`33ae5412`。不要用旧A150非因果/IFETCH镜像运行标准后端。
- 实验镜像SHA256：`91231c1276114d037973983cf15b1dbcfd7ee48e9d215bdc71c758da9fc9bd43`。用户确认已加载；文件哈希、ABI及BDF映射不是加载镜像的密码学读回认证。
- 原始host基线：`e1516238`；prepared-GQA：`255c05b1`；可选prefix/中断修复：`cb5c4d3f`；Llama固定长度模型/性能：`e8ff17ed`。
- EOS真实模型runtime：`a5374b15`；独立审计工具清单完整性修复：`4f8737f9`。不要覆盖已冻结runtime来“升级”证据。
- 完整host回归：127项，最新审计修复后13.989s，[记录](evidence/generate-manifest-completeness01/review.json)。没有运行新的RTL或改变当前bitstream。

先按source-reproduction生成独立硬件结果；人工烧录并确认设备后，再按模型指南创建独立host结果。每次都用新的输出路径，保留provenance/summary/calls/raw logits、控制台日志和benchmark原始samples。现有通过结论不自动授予新构建产物。

## 当前性能应如何表述

Llama128输入、4输出的重复测量中，请求P50 full38.043s→prefix24.061s，TTFT26.520s→14.732s；生成吞吐0.10794→0.16241 tokens/s。CPU对应请求P50约4.38s、吞吐约0.90 tokens/s。吞吐采用总生成token/总测量请求时间，包含prefill、排除加载/tokenization/文本decode/服务排队。此次实现证明可用链路，尚未达到CPU加速效果。

1024输入检查的tile数2,196,992→1,164,800，上传17,997,758,464→9,542,041,600字节；这是每条teacher-forced或free轨迹的量。数值检查只跑一次，不据此声称稳定性能或吞吐。

## 明确保留的问题

1. 一次CPU native参考logits漂移原因未解释；原始结果保留。当前client在设备打开前要求两次native及固定软件参考逐位一致；未放宽容差。
2. 物理DMA/PCIe故障及安全恢复不在现有授权可自动执行的范围。该步骤未通过，也未被软件模拟替代。需另行设计和验证协调fabric/HBM/PCIe恢复后才可投入无人值守服务。
3. 生产CDC/复位发布、广泛模型质量、服务并发/batch、采样/beam及支持域以外mask不属于已通过范围。不得用本实验验收声称这些能力可用。
4. 性能瓶颈仍包括每tile控制提交/轮询与传输；没有把未来优化预估当实测收益。本轮交付不承诺快于CPU。

以上保留项是交付的实际能力边界和后续工程方向，不是尚在后台运行的任务。当前计划内矩阵与EOS测试已全部完成并独立审计。
