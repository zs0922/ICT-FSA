# 优化后FPGA与CPU对照

model name	: Intel(R) Xeon(R) Silver 4109T CPU @ 2.00GHz

在151上读取上一轮保存的相同Q/K/V、tokens和模型权重，CPU预热1次，再循环5组各5个输入，共25次取中位数。FPGA数据使用前一轮5次热调用中位数，并非同步交错测试。CPU线程数分别1和4，interop=1。

|任务/seq|CPU单线程 ms|CPU四线程 ms|FPGA缓存热调用 ms|
|---|---:|---:|---:|
|attention/16|0.143|0.207|0.391|
|attention/64|0.202|0.268|0.655|
|attention/128|0.326|0.380|0.865|
|attention/256|0.787|0.575|1.562|
|model/16|1.520|2.032|2.869|
|attention/1024|16.779|6.812|17.258|

当前没有端到端加速优势。seq1024接近单线程CPU，但比4线程CPU慢约2.53倍；微型模型比单线程CPU慢约1.89倍。小任务增加CPU线程反而增加开销，不应统一假设多线程总是更快。

口径：CPU使用现有ReferenceBackend的PyTorch SDPA，FP16量化输入转FP32计算，含输入验证/转换和输出封装；不是CPU最优实现或所有线程数的调优结果。FPGA包含绑定、DMA、MMIO投递及读回，使用现有FP16/FP32硬件算术；输出误差保存在JSON，不要求与FP32 CPU逐位一致。本次CPU不访问FPGA。模型为随机权重非因果编码器，非自回归LLM。

FPGA首次计划编译和会话初始化不包含在热调用表中。seq1024首次完整调用仍为226.50ms。CPU和FPGA小样本、非同时执行的结果可能受主机负载影响，不能把接近单线程CPU视为稳定胜出。

下一步优先缩减约16.33ms的指令投递，而非继续减少已经缓存掉的编译。板端批量取指需要独立RTL阶段；在动硬件前还应测量FIFO空和依赖阻塞，建立可达到的性能上界。

复跑（不访问板卡，结果目录必须不存在）：

```bash
cd "$SRC"
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 "$FSA_PYTHON" examples/llm/benchmark_cpu.py \
  --runs "$WORK/results/plans-attention-01" "$WORK/results/plans-model-01" "$WORK/results/plans-seq1024-01" \
  --out "$WORK/results/cpu-plans-new" --threads 1 --rounds 5
```

四线程时把环境变量和--threads都改为4，另选新输出目录。原始结果在151的ict-fsa-a150-llm-attempt01/results/cpu-plans-01和cpu-plans-4threads-01。
