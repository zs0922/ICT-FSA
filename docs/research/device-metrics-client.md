# SA01 可选设备测量客户端（MET1 ABI 1）

本页介绍软件读取方式和报告口径。客户端实现位于
[`examples/standard_attention/device_metrics.py`](../../examples/standard_attention/device_metrics.py)，
默认 attention 路径保持原样。只有包含 MET1 计数硬件的新镜像可以使用；原有 SA01 镜像缺少 MET1 时明确报错，不用主机等待时间冒充设备计数。

目前客户端测试使用模拟寄存器，**不代表 FPGA 已测得任何新性能数据**。MET1 能力值也不证明加载了某个特定 bitstream；仍需记录实际烧录确认、镜像哈希、源码提交和设备/BDF。

## 接入已有后端

测量对象与 `AttentionBackend` 复用同一个独占 transport 和 MMIO 映射。示例中的 `backend`、输入 `q/k/v` 和 `provenance` 来自已经完成设备与镜像确认的调用程序；这不是自动发现设备或烧录脚本。transport 需显式允许 MET1 的 COMMAND/INDEX 两个寄存器写入。

```python
import json
from pathlib import Path
from device_metrics import DeviceMetrics

# 使用实际 routed 时钟报告/运行配置；不通过客户端猜频率。
metrics = DeviceMetrics(
    backend.transport,
    base=backend.port.base,
    clock_hz=150_000_000,
    provenance={
        "clock_source": "本次 routed clocks 报告的路径及 SHA256",
        "source_commit": "本次镜像的完整源码 commit",
        "bitstream_sha256": "实际烧录文件的 SHA256",
        "programming_confirmation": "操作人员确认/烧录记录的标识",
        "device": "xdma0",
        "bdf": "0000:18:00.0",
        "workload": "模型/输入输出长度/头维度/精度/因果语义",
        "test_run_id": "本次独立结果目录标识",
    },
)

measurement = metrics.measure()
try:
    # 一次窗口覆盖全部 tile/descriptor，不要每个 tile 读完整 72 项。
    with measurement:
        output, host_trace = backend.attention(
            q, k, v, query_start=0, causal=True, timeout_seconds=10)
finally:
    # 即使 workload 抛异常，也保存已冻结的部分计数或采集失败原因。
    payload = {"device_metrics": measurement.report,
               "metrics_capture_error": measurement.capture_error}
    Path("device-metrics.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
```

示例的输出路径应置于新的运行目录；调用者负责避免覆盖旧数据。`finally` 中保存报告后原始异常仍向上传播。若需要在多次调用间复用，可反复使用同一个 `metrics.measure()`；每次 START 清空计数并递增 epoch。

调用前必须保证 SA01 没有 BUSY/PENDING/DONE/ERROR。正常后端自行完成 descriptor ACK；测量客户端不发送 ACK，不清除错误，也不取消 DMA。异常后的 STOP 仅冻结观察数据，**不会停止 attention**，原有 workspace 仍须保留直至外部确认硬件静止。

旧 transport 若拒绝 MET1 地址，不能通过捕获异常后跳过计数来伪造成功。需要明确启用相应寄存器访问；缺少能力、写入未接受、epoch 改变、读到混合快照均报错。

## 寄存器与读取一致性

以下是 SA01 页内偏移，基址由调用者提供。

| 偏移 | 含义 | 访问 |
|---|---|---|
| `0x20` | MET1 标识 `0x4d455431` | 只读 |
| `0x24` | metrics ABI，当前为 1 | 只读 |
| `0x28` | bit0 RUNNING、bit1 SNAPSHOT_VALID、bit2 OVERFLOW、bit3 FAULT_SEEN、bit4 PARTIAL | 只读 |
| `0x2c` | 1 START、2 STOP | 命令，全字写入 |
| `0x30` | 计数/时间戳索引 0…71 | 读写 |
| `0x34`、`0x38` | 所选 64 位值低、高 32 位 | 停止后的有效快照只读 |
| `0x3c` | bank 元素数，当前为 72 | 只读 |
| `0x40` | 32 位 epoch | 只读 |

客户端构造只做能力读取。START 后校验 RUNNING 和 epoch 递增；STOP 后确认快照冻结。每次索引写入都有回读；完整 bank 读取前后重新校验 status/epoch，发生并发重启时丢弃整份混合结果。双 32 位读取之所以可行，是因为 STOP 后硬件 bank 冻结，而非假定两个 MMIO 读取原子。

这些检测不能代替设备独占，也不能检测任意损坏的硬件：例如不遵守冻结协议而偷偷改值的硬件不是一个合规 MET1 实现。transport 出现异常后仍可能存在正在运行的计算或计数；客户端不自动重试。

## JSON 报告的共同口径

报告 schema 为 `ict-fsa.device-metrics` version 1，保留完整的原始数组及具名计数。核心字段包括：

| 字段 | 含义 |
|---|---|
| `capability`、`provenance` | ABI、源码/镜像/设备/负载来源 |
| `timebase` | 显式 DUT 频率及来源；客户端没有实测频率 |
| `window` | epoch、START/STOP 全局 tick、采样边界 |
| `raw_values`、`raw` | 原始 uint64 数据，不丢弃异常样本 |
| `event_ticks` | 相对 START 的事件时间；未发生事件转换为 `null` |
| `stages` | 每单元七类周期计数及其占测量窗口比例 |
| `derived` | 周期换算、AXI 有效字节、PV 有效 lane 比例和局部算术强度 |
| `status` | overflow/fault/partial 和全部一致性失败原因 |
| `host_timing_seconds` | START、STOP、快照读取与调用体的主机墙钟开销 |

测量周期为 START 和 STOP **之间**的所有 DUT 时钟边沿，不包含 START/STOP 两个边沿：

```text
START edge       sampled edges                    STOP edge
relative tick 0  1, 2, ..., elapsed                 elapsed + 1
elapsed = stop_global_tick - start_global_tick - 1
```

全局 tick 饱和时置溢出标记，该窗口不可作为有效性能结果；没有自动回绕推算。

因此 `elapsed_seconds` 也包含主机迟迟未提交下一条 descriptor 的设备空闲时间。`descriptor_envelope_seconds` 只是第一条 descriptor 被接收至最后一次 done 的事件时间差，也包含内部主机间隙；两者均不能标成“纯算术时间”。

每个单元的分类是 idle/progress/input_wait/feedback_wait/output_backpressure/control/fault，七项之和等于窗口周期。不同单元以及 AXI 通道可以并行，不能把各单元等待时间相加当作整机停顿。`arith_active_cycles` 与分类可重叠，feedback_wait 期间可能有算术流水正在运行。有效 PV lane 比例也不能当作全局 bubble 比例。

读写 payload 仅统计 SA01 memory master 接收的 R/W beat ×32 字节，不包括其他 master 上的主机上传/下载流量；它不包括地址/响应协议开销，也不是物理 HBM 总线真实传输量。`partial_pv_flops_per_observed_axi_byte` 仅按 PV 有效 MAC ×2 FLOP 除以观察到的 AXI payload，**没有包含 QK、softmax、归一化的算术量**，不可冠以完整 attention 算术强度。

## 有效性与测试范围

`valid_complete_window` 要求冻结、无溢出/故障/partial，且满足：

- busy + idle = elapsed；每个单元的七类周期之和 = elapsed。
- descriptor 接收数与 done 数相等。
- 有效 PV MAC lane 数 ≤ slots，slots = MAC issue 数 ×16。
- 相对时间戳落在采样窗口内，START/STOP 全局 tick 与 elapsed 一致。

这些检查不是数值正确性、模型生成成功或整板发布验收。异常数据保留，`derived.interpretation_valid=false`；图表和汇总程序应排除它们，不能把保留的派生数字作为有效性能结论。

运行无板卡依赖的客户端测试：

```bash
python3 -m unittest discover -s examples/standard_attention \
  -p test_device_metrics.py -v
```

测试覆盖缺少 capability、忙状态拒绝 START、忽略的命令/索引写入、跨 epoch 混合快照、64 位拆分读取、异常 STOP、原异常保留、partial/overflow 标记、守恒校验和派生指标。这些测试使用模拟 transport；RTL 仿真、布局布线和真实板上验证必须分别记录，不能由此替代。


## 标准模型 runner 的显式开关

`examples/standard_attention/run_pretrained_fpga.py` 已接入可选测量。在原有完整命令后增加以下三个参数；使用前须已生成、验证并人工烧录包含 MET1 的镜像，而非继续使用原 SA01 镜像：

```bash
--device-metrics \
--metrics-clock-hz 150000000 \
--metrics-clock-source '本次实际 routed 时钟报告路径及 SHA256'
```

频率和来源必须显式提供，没有默认频率。`--dry-run` 即使带这些参数，也只进行文件/模型预检查，不构造 transport、不探测 MET1。

正常运行新增 `device-metrics.jsonl` 和最终汇总 `device-metrics.json`。每个正常或失败窗口结束后立即追加一行 JSONL 并 flush，写入发生在设备窗口和请求计时之外；不必等全部模型测试结束。后续请求若被 SIGTERM/SIGKILL 或进程崩溃中断，之前已 flush 的完整行仍可单独分析。未完成的最后一行不能当作完整窗口，当前尚未 STOP 的窗口也不会凭空恢复。这里不保证断电持久性，不安装信号处理器，不做设备重置。

其中：

- `teacher_forced` 与 `free` 各自覆盖一个完整 FPGA 后端模型请求，跨越全部层、token、head 与 tile。
- 启用 `--benchmark-pairs` 时，每个 FPGA 冷启动/预热/测量请求分别形成一个窗口。`benchmark_fpga_000000` 等标签按 FPGA 请求出现顺序与 `benchmark/samples.jsonl` 中 FPGA 行对应。
- CPU/native 轨迹完全不发送 MET1 命令。未传 `--device-metrics` 时，既不探测能力，也不生成该新增结果文件。
- 窗口包括模型在 CPU 上运行的其他算子、CPU 投递间隙和设备工作；仍不能把总窗口称为纯 FPGA 算术时间。原 tokenized-input 请求计时不包含 START/STOP/读取 bank 的额外开销，这些开销单独保存在每个窗口的 `host_timing_seconds` 中。
- 失败时保存已得到的窗口或采集错误，继续抛出原异常；没有自动重试或设备重置。若日志写入同时失败，保留原始 workload 异常，并将次级错误放入内存记录的 `journal_error`（最终汇总可写时一并保存）；不会重试。成功计算后若日志无法保存，也明确报错。结果文件的 `workload_returned` 与 report 的 `valid_complete_window` 分别表示 Python 请求是否返回、计数窗口是否自洽，两者都不能代替数值验证。

运行 runner 的无模型依赖控制流测试：

```bash
python3 -m unittest discover -s examples/standard_attention \
  -p test_device_metrics_runner.py -v
```

该测试对真实 runner 模块注入轻量 Torch/Transformers、模型和 transport 桩，覆盖开关关闭、dry-run、CPU 排除、teacher/free 与 benchmark 窗口数量和失败结果保存，并验证首个窗口在后续请求抛异常之前已落入 JSONL、日志故障不会覆盖原始 workload 异常。它不进行模型数值回归，也不声称已有板级计数结果。
