# P1 主机测量与设备窗口对账（离线工具已验证，尚非板测结果）

2026-12-02。入口：[`p1_host_measurement.py`](../../examples/standard_attention/p1_host_measurement.py)。
本工具不打开设备、不创建模型、不烧录、不自动恢复硬件；默认 CLI **仅读取 JSONL**。
已具备 MET1 的标准模型 runner 继续使用其原有 `--device-metrics` 与 benchmark 流程，
不要为了本工具另造第二套模型调度。P1 增补的是独占诊断实验的 polling 观测与单次
attention/分组 attention 的统一墙钟对账。这里的 request 指一次单 head/grouped attention 调用，**不是完整模型生成请求**。
未做板测，没有新增吞吐结论。

## 1. 尽量复用已有接口

- `AttentionBackend.attention/grouped_attention` 已提供 prepare/upload/control submit/
  wait/download/total，不重复逐 tile 打点；每个 head 的其他时间和分组管理时间由差额保留。
- `DeviceMetrics.measure()` 已保证 START/STOP/冻结读取、守恒检查和异常保存；直接复用。
- `DescriptorPort.wait()` 仍负责 timeout、完成 ID、ACK、poison。PollObserver 仅在其
  `wait()` 内包装已有 read/sleep，不改变读写序列，也不清除错误或发起重试。
- 原 `run_pretrained_fpga.py` 与后端默认路径完全未改。

## 2. 原始日志协议和实验身份

每行 JSONL 是 `ict-fsa.p1-request` version 1；使用新的独立目录、`open('x')`，每次
请求结束 flush。失败请求也保存后重新抛异常，不继续复用可能仍在运行的 workspace。

必须记录 `source_commit/bitstream_sha256/device/bdf/shape/precision/causal/
numerical_contract/clock_source`，另外应补：烧录确认、host/kernel/driver/PCIe LnkSta、
CPU 线程数和频率策略、native/Python submit、causal-prefix、poll interval、输入种子、
模型快照和 prompt/token hash。字段存在不等于身份已验证，脚本不会认证板上 bit。

每次记录 `session_cold/warmup/measured` 之一和唯一 request ID。session cold 仅指同会话
首次请求，不能叫断电冷启动。至少 3 次 warmup、10 次 measured；保留 cold、warm、
失败值，不将它们混入 measured 均值。不同模型、形状、bit、提交方式不得合并。

`backend_trace` 保留原始细项；`poll_observation` 是本请求累计计数差，不保留数十万条
逐 tile Python 对象。`device_metrics` 原封保留 MET1 原始银行、状态和完整性原因。
只有 valid complete window 才输出派生设备指标；这仍不是数值 PASS。

## 3. 可集成调用示例

下面代码置于已经校验输入、独占 transport、核验 BDF/镜像的测试程序中；不是另一个
自动打开板卡的脚本。`backend/q/k/v/provenance/metrics` 均由该程序提供。
若镜像没有 MET1，显式设 `metrics=None`，只能分析 host，不冒充设备计数。

```python
import json
from pathlib import Path
from p1_host_measurement import PollObserver, measure_request

# 只能在 backend 空闲且无并发调用时安装；原 port 实例和失败状态始终保留。
original_port = backend.port
observer = PollObserver(original_port)
backend.port = observer
try:
    with Path('new-run/p1-requests.jsonl').open('x') as stream:
        for index, phase in enumerate(['session_cold'] + ['warmup']*3 + ['measured']*10):
            # 若测量包含 cast/FTZ、KV preparation/cache，放进 callback 内，不能预热后
            # 将每次必需的工作移到计时之外。固定随机输入的创建须另报边界。
            def request():
                return backend.grouped_attention(q, k, v, query_start=query_start,
                                                  causal=True, timeout_seconds=10)
            try:
                output, row = measure_request(
                    request, provenance=provenance, phase=phase, request_id=str(index),
                    observer=observer, metrics=metrics)
            except BaseException as exc:
                if hasattr(exc, 'p1_record'):
                    stream.write(json.dumps(exc.p1_record, allow_nan=False)+'\n')
                    stream.flush()
                raise
            # 数值参考比较另存结果；完成不等于数值已通过。
            stream.write(json.dumps(row, allow_nan=False)+'\n')
            stream.flush()
finally:
    backend.port = original_port  # 恢复引用，不恢复/清除硬件故障状态。
```

实际测量脚本应先创建新的目录（`exist_ok=False`），数值验证使用相同 precision/FTZ/
causal/padding 合同。不要把 callback 改成只包含 wait：整个 attention 计算调用的准备、
上传、提交、等待、下载都必须包含。

默认保留原 `poll_seconds=0.0001`。此工具不做策略扫描；若以后增加策略开关，必须在
独立实验中记录，并比较观察器启用/关闭开销。`sleep(0)` 是 yield，不是忙自旋。

## 4. 每个数字的含义

| 字段 | 含义/不可推断之处 |
|---|---|
| instrumented_call_seconds | 外层完整诊断调用墙钟，含观察器记账、MET1 START/STOP/快照读取和 callback；不含调用前参数预检及调用者写日志 |
| request_seconds | callback 墙钟，包括输入处理和原后端工作，是外层总窗口的子集；不含 MET1 START/STOP/读取及写日志 |
| outside_callback_seconds | 外层总窗口减 callback；含 MET1 与汇总记账，不能仅称为 MET1 硬件访问成本；callback 尚未开始即失败时为 null |
| host_phases | 原后端五段计时之和，head_other/group_other 使后台总耗时守恒 |
| outside_backend_seconds | callback 中后端以外工作；不是自动等同完整模型 CPU 开销 |
| poll_reads | wait 中首次 DONE/ERROR 之前的 STATUS 读次数，包含该次完成/错误读取，排除 ACK 后检查 |
| incomplete_polls | 未见 DONE/ERROR 的 STATUS 读数；不是精确设备忙周期 |
| sleep_calls | 实际调用 sleep 次数；立即完成时为 0 |
| requested_sleep_seconds | 传给 sleep 的时长之和；不是实际调度等待 |
| observed_sleep_seconds | sleep 调用的主机墙钟，包含 OS 调度；观察器本身有额外开销 |
| failed_waits | wait 抛异常的次数，原 poisoned/inflight 状态继续保留 |
| device_metrics | 原 MET1 窗口，可含主机间隔，不能把 elapsed 或 busy 当纯算术耗时 |

MET1 START/STOP/read 成本在原报告 `host_timing_seconds` 单列。研究完整系统开销时必须
同时报告 `instrumented_call_seconds`、`request_seconds` 和差额，以及这些仪表成本；不能只展示排除仪表后的子窗口。不将仪表访问成本当作算法加速。poll observer 不增加 MMIO
事务，但增加 Python 调用和计时，故不能将开启诊断的时间直接和关闭诊断的基线作优势比较。

不同阶段/AXI 等待可能重叠，不相加成“总 bubble”。主机 wait 已含轮询和设备工作，
不能再加设备 busy；host upload 字节和 SA01 AXI beat 属于不同接口，也不能混称 PCIe带宽。

## 5. 离线复现

```bash
python3 -m unittest discover -s examples/standard_attention -p 'test_p1_host_measurement.py' -v
python3 examples/standard_attention/p1_host_measurement.py \
  /absolute/new-run/p1-requests.jsonl --out /absolute/new-run/p1-summary.json
```

汇总器不覆盖输出、不访问硬件、不平均不同 phase/身份、不自动宣布加速或正确。
损坏/截断 JSONL 明确失败，先保留原文件；可以另建只包含已完成完整行的副本，记录截断原因。
已有模型日志仍由 `benchmark_requests`/native benchmark 汇总器处理；其 TTFT、decode
与包含 prefill 的 tokens/s 不能从单 attention callback 的本工具伪造。

## 6. 下一轮板测验收矩阵

1. 同一 bit、同一输入，关闭/启用观察器各测 cold+warm+10 次；量化仪表扰动。
2. prefill/decode 分开，扫描 d=16/64/128、seq=16/64/128/512/1024、有效 query=1/16，
   同时记录请求数、tile 数、上传/下载字节和 MET1 descriptor/done。
3. host 阶段总和+差额=墙钟；设备独占分类各自守恒；不同窗口不强行相等。
4. DMA size/PCIe LnkSta 与 poll 策略另做独立实验，未实现之前不称通信饱和。
5. 回到完整模型，报告模型、输入输出 tokens、TTFT、decode tokens/s、含 prefill
   tokens/s、总请求时间和数值通过率；不要以单 tile 改善取代端到端结论。

离线测试另覆盖 MET1 enter=2s、callback=20s、exit/read=5s 的假时钟：
外层必须为27s、callback为20s、差额7s；callback/STOP失败仍保留同样时间，
START失败保留2s外层且不STOP未获得的窗口。所有时间均为测试桩，不是板测数据。
