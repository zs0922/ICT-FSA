# A150 主机指令准备优化

保持 A150/APB100 bitstream、PE 和 ISA 不变。优化的是 Python 指令构建与编码，
不是 FPGA 取指硬件，也不改变无 mask attention 的语义。

## 两个实现

1. 快速编码：直接按现有 ISA 位域生成 uint32 指令字，避免为每个字段构造临时对象。
   边界、随机流、真实 attention 指令流都与旧编码逐字比较；自定义指令类型回退到
   它自己的编码方法，这不是 attention 计算的软件回退。
2. 编译计划：缓存指令字与地址布局，每次调用重新绑定并上传 Q/K/V，读取新的输出。
   不缓存输入值或 attention 结果。同形状、配置和编译器版本才能复用。

默认缓存最多 8 项、估算 Python 占用 32 MiB，超限按 LRU 淘汰；超大计划只用于当前调用。
外部持有的显式 plan 不计入缓存容量，应用需要自己释放。淘汰不会使仍被调用者持有的
真实 plan 失效，但跨后端、修改/复制或配置改变后的 plan 会拒绝执行。
所有调用仍串行；保留设备锁、全局分配器作用域和失败后禁止复用的行为。

```python
with FsaBackend(export=export_dir, device=device, bdf=bdf,
                loaded_confirmation=operator_record,
                encoder="fast", cache_capacity=8) as backend:
    # 可选：模型初始化时编译，须单独计入首次开销。
    plan = backend.prepare(256, 256)
    y1 = backend.execute(plan, q1, k1, v1)
    y2 = backend.execute(plan, q2, k2, v2)
    # 也可以自动按形状查缓存。
    y3 = backend.attention(q3, k3, v3)
```

默认 encoder 保留 legacy；性能路径显式选择 fast。cache_capacity=0 禁用缓存。
显式 execute 记录 plan_reused，不冒充 LRU 查找命中。热命中的 build/encode 时间为零，
首次费用记录在 plan 和 cache_info 中。绑定、输入搬运、投递、等待、输出搬运仍每次发生。

## 复跑与读数

先完成主 README 中的 Python 环境、设备映射、bitstream 身份确认。

```bash
cd "$SRC"
"$FSA_PYTHON" -m unittest discover -s tests -p 'test_attention*.py' -v
"$FSA_PYTHON" -m unittest discover -s tests -p test_fast_encode.py -v
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1

timeout --signal=TERM --kill-after=10s 7200s \
  "$FSA_PYTHON" -u examples/llm/benchmark_plans.py \
  --export "$EXPORT" --device "$DEVICE" --bdf "$BDF" \
  --loaded-confirmation "$CONFIRMATION" \
  --out "$WORK/results/plans-attention-01" --repeats 5

# attention 通过后再运行微型非因果编码器。
timeout --signal=TERM --kill-after=10s 7200s \
  "$FSA_PYTHON" -u examples/llm/benchmark_plans.py \
  --export "$EXPORT" --device "$DEVICE" --bdf "$BDF" \
  --loaded-confirmation "$CONFIRMATION" --task model --seqs 16 \
  --out "$WORK/results/plans-model-01" --repeats 5
```

每条命令必须用新结果目录。有设备权限不足时使用 sudo，并显式传递
OMP_NUM_THREADS=1、MKL_NUM_THREADS=1 和上述绝对路径。

三组依次是 legacy（不缓存、旧编码）、fast_uncached（不缓存、快速编码）、
cached_fast（快速编码加缓存）。三组共享同一批输入，每组冷调用一次再测五次，
每次更换数值；默认全部和 PyEasyFloat 逐位比较，同时与 legacy 输出逐位比较。
legacy 也经过新的计划绑定层，因此是同版控制变量对照，不是历史软件原样计时。
模式顺序固定，短调用仍可能受主机抖动影响，不应从单次最小值推断加速。

可追加 --seqs 1024；默认仍做 PyEasyFloat。--reference legacy-only 只对比旧编码的
FPGA结果，减少参考耗时，但不能宣称完成独立 PyEasyFloat 验证。
--prepare-first 将 cached_fast 的计划编译显式提前，prepare_s 单独保存，不能隐藏首次成本。

manifest.json 保存冷调用、热调用分布、逐阶段耗时、cache_info、FPGA调用数、
输入输出数组、源码身份和环境。硬件计数器时间仅是执行窗口；wall_s 才包含主机
构建/编码、序列化、搬运、投递和读回。模型 wall_s 包括 CPU 层，当前测试不收集逐头
trace，不能直接与此前含 trace 的模型时间计算加速比。模型仍是随机权重非因果编码器，
不是 causal LLM。性能结果见 host-optimization-results.md。
