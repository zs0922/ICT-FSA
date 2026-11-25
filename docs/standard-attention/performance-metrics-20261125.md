# 重复性能指标汇总（2026-11-25）

从已归档 samples.jsonl.gz 重新计算，仅统计10次 measured 请求；每配置另有1次session-cold、3次warmup。全部为batch1、固定生成4个token，非EOS服务吞吐测试。CPU为eager FP32；FPGA使用FP16 Q/K、FP32 V/FTZ，模型其余部分仍在CPU。

TTFT为首token时间的P50。decode tokens/s = Σ(输出token数−1) / Σ(末token时间−首token时间)，本表为30/10次decode总秒数。包含prefill的tokens/s = 40/10次完整请求总秒数。两者均使用总量之比，不使用中位数倒数。计时从tokenized输入开始，到最后token选择结束；不含模型加载、tokenization、文本decode或排队。

## 当前prefix方案与同会话CPU

| 模型 | 输入/输出token | 执行方式 | TTFT P50(s) | decode tokens/s | 含prefill tokens/s |
|---|---:|---|---:|---:|---:|
| Qwen3-0.6B | 32/4 | CPU | 0.690 | 5.116 | 3.114 |
| Qwen3-0.6B | 32/4 | FPGA attention + CPU | 1.856 | 0.884 | 0.760 |
| Qwen3-0.6B | 128/4 | CPU | 1.791 | 5.038 | 1.644 |
| Qwen3-0.6B | 128/4 | FPGA attention + CPU | 12.089 | 0.349 | 0.190 |
| DeepSeek-R1-Distill-Qwen-1.5B | 32/4 | CPU | 2.146 | 2.850 | 1.245 |
| DeepSeek-R1-Distill-Qwen-1.5B | 32/4 | FPGA attention + CPU | 2.934 | 0.989 | 0.663 |
| DeepSeek-R1-Distill-Qwen-1.5B | 128/4 | CPU | 3.935 | 2.260 | 0.744 |
| DeepSeek-R1-Distill-Qwen-1.5B | 128/4 | FPGA attention + CPU | 11.296 | 0.436 | 0.218 |
| Llama-3.2-1B-Instruct | 32/4 | CPU | 2.048 | 3.496 | 1.360 |
| Llama-3.2-1B-Instruct | 32/4 | FPGA attention + CPU | 3.232 | 0.750 | 0.553 |
| Llama-3.2-1B-Instruct | 128/4 | CPU | 3.370 | 2.934 | 0.901 |
| Llama-3.2-1B-Instruct | 128/4 | FPGA attention + CPU | 14.732 | 0.312 | 0.162 |

## 请求耗时与测试量

P50为整个请求耗时；测量累计为10次请求之和，不包含warmup、冷启动、软件参考、加载和证据审查，不能解释为整个测试作业墙钟时间。

| 模型 | 输入/输出 | CPU P50(s) | FPGA full P50(s) | FPGA prefix P50(s) | prefix十次累计(s) |
|---|---:|---:|---:|---:|---:|
| Qwen3-0.6B | 32/4 | 1.193 | 5.587 | 5.221 | 52.665 |
| Qwen3-0.6B | 128/4 | 2.393 | 27.066 | 20.437 | 210.205 |
| DeepSeek-R1-Distill-Qwen-1.5B | 32/4 | 3.075 | 6.244 | 5.968 | 60.293 |
| DeepSeek-R1-Distill-Qwen-1.5B | 128/4 | 5.384 | 24.073 | 17.987 | 183.182 |
| Llama-3.2-1B-Instruct | 32/4 | 2.934 | 7.367 | 7.246 | 72.308 |
| Llama-3.2-1B-Instruct | 128/4 | 4.384 | 38.043 | 24.061 | 246.288 |

## 优化依据

prefix跳过prefill中完全被causal mask遮蔽的KV块；decode仍访问所有可见历史块。Qwen/DeepSeek decode吞吐变化很小，不能把TTFT改善说成decode等幅加速。Llama128 decode全量0.266→prefix0.312 tokens/s是同一测试中的观察值；该机制不减少decode块数，不能单凭这些顺序测量认定因果关系。

Llama full128→4同10次请求的平均阶段成本：描述符提交13.0162s(35.12%)、等待/轮询8.8053s(23.76%)、上传4.1079s(11.09%)、准备1.3625s(3.68%)、下载0.5867s(1.58%)；请求均值37.0580s。其余为head内部残差及head外模型/框架工作，详见[控制开销](llama-instruct-performance.md#measured-control-path-costs-full-grid1284)。不能将轮询时间当纯硬件执行时间，也不能把独立阶段中位数相加。

下一步先在相同bit下验证原生有序批量MMIO提交，保留26字描述符读回/START/job检查；然后独立RTL阶段评估描述符队列、板端连续tile执行及数据驻留。针对decode，优先评估板端KV常驻与增量更新，避免每步重复上传历史KV。所有收益须重新测TTFT、decode与含prefill吞吐；当前FPGA端到端仍慢于CPU。

[全部24行CSV](performance-metrics-20261125.csv)包含full/prefix各自CPU参考、源样本路径和SHA256，方便追溯。长上下文和EOS一次性数值测试没有混入重复性能表。
