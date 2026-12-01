# SA01 设备测量规范 v1（MET1）

本阶段从 `a5fadd04cfaf90630437941c1ed93ff04a8ae9d0` 建立独立分支
`codex/sa01-device-metrics`。目标是把现有主机墙钟拆解为有定义的设备事件，
先建立可信的瓶颈画像；不改变 PE、浮点算法、流水深度、descriptor ABI 或调度。
已有硬件/板测结果保留。**旧 SA01 bit 不含 MET1；新增 RTL 需要重新布局布线和烧录，
软件通过不等于已经取得板上计数。**

## 1. 一次测量究竟包括什么

调用者独占设备和 workspace，确认本次加载的 bit 和 BDF。测量按以下顺序进行：

1. 只读探测 SA01 和 MET1 capability；记录源码、bit 哈希和时钟来源。
2. 设备 clean/idle 时写 MET1 START；此操作只启动观察器，不提交 attention。
3. 执行原有后端，可以包含多个 descriptor、head、层和 token。
4. 等待全部完成且 ACK 后写 MET1 STOP，冻结同一计数银行，再读取 72 个 64-bit 值。
5. 保存原始值、状态、epoch、计时口径、主机 start/stop/read 开销和守恒检查。

START 边沿 S 和 STOP 边沿 T 不采样，`elapsed_cycles=T-S-1`。事件相对时刻为
`event_tick-S`，第一个有效采样边沿偏移 1，缺失事件编码为 UINT64_MAX。
空窗口合法但没有可计算的占比。时间戳来自同一个 DUT 时钟，不跨 CDC 采样时钟。

窗口内可能包含 CPU 运算、输入准备、DMA 上传、MMIO 提交/轮询和任务之间的间隔。
因此 `elapsed_cycles / clock_hz` 是**设备时钟观察窗口**，不是纯算术时间。
`core_busy_cycles` 是顶层 datapath busy 的累计值，包含访存、控制、等待及故障；
也不是纯算术时间。主机 TTFT/decode tokens/s 等原有计时独立保留。

异常时可 STOP 保存部分窗口；STOP 不取消运算、不清理 DMA、不释放 workspace。
错误恢复仍遵循现有后端的 quiescence 规则。不能手工清除错误使测量“通过”。

## 2. MMIO 与兼容性

使用同一个 SA01 256-byte 页，NM37 映射仍由现有工程提供（当前 0x9000）。
下表均为页内偏移，原 0x00–0x18 和 descriptor 0x80–0xe4 的定义不变。

| 偏移 | 寄存器 | 含义 |
|---|---|---|
| 0x20 | capability | 0x4d455431，MET1 |
| 0x24 | ABI | 1 |
| 0x28 | status | bit0 running、bit1 snapshot_valid、bit2 overflow、bit3 fault_seen、bit4 partial |
| 0x2c | command | 全字写 1 START / 2 STOP，读 0 |
| 0x30 | index | 全字写 0–71，读回选择值 |
| 0x34 / 0x38 | value low / high | 仅允许读取已停止的有效快照 |
| 0x3c | count | 72 |
| 0x40 | epoch | 每次 START 加一；回绕标记 overflow |

运行中 START、非 idle START、非法命令/索引、部分字节命令或读取未冻结数据均返回
SLVERR。mmap 不能可靠呈现所有总线错误，所以软件还要核验 status、epoch 和索引回读。
整个读取前后的 epoch/status 必须一致；需要独占访问，不能依赖该检查替代互斥。

## 3. 原始计数目录

计数器为 64-bit 饱和累计，溢出不能静默回绕。事件时间戳单独处理。

| 索引 | 项目 | 单位 / 规则 |
|---|---|---|
| 0–2 | elapsed、core busy、core idle | cycles；busy+idle=elapsed |
| 3–5 | descriptor、done、error | 前两项握手/完成事件数，error 为 cycles |
| 6–7 | LOAD、DOT command | 成功握手数，不是 QK 运算完成数 |
| 8–12 | AR、R、AR stall、R gap、R stall | 请求数、beat 数、后三项 cycles |
| 13–18 | AW、W、B、AW stall、W stall、B gap | 请求/beat/响应数、后三项 cycles |
| 19–23 | score、weight、V、numerator、output | 成功流握手数 |
| 24 | score keep | score 传输时 keep mask 的 popcount 累计 |
| 25–27 | PV useful MAC lanes、MAC slots、group issues | 有效 lane 数、每次 issue 的 16 槽、issue 次数 |
| 28–55 | 4 阶段 × 7 类 | finalize / softmax / PV / normalize，各自 cycles |
| 56–59 | 4 阶段 arithmetic residency | 包括必要反馈等待的算术调度驻留周期 |
| 60–65 | first descriptor、last done、first score/weight/numerator/output | 相对 tick |
| 66–69 | last R、last B、first DOT、last DOT | 相对 tick |
| 70–71 | START、STOP | 全局 DUT tick |

四阶段的互斥类别为：idle、progress、input_wait、feedback_wait、output_backpressure、
control、fault。**每个阶段自身七项之和等于 elapsed；不同阶段可以重叠，不能相加。**
各状态和相位的精确定义见 [阶段事件规格](device-stage-events.md)。

R gap：已经接受 AR、仍欠 read beats，且 RVALID=0。R stall：RVALID=1、RREADY=0。
B gap：已经接受 WLAST、仍等待 B，且 BVALID=0，可能包含 AW 尚未接受的时间。
这些是接口上观察到的条件，不能直接标成“HBM 本体延迟”。AXI 各通道等待也会重叠。
OUT 计数是 normalize→writer 接受的结果，不是外部写响应；最后 B 独立记录。

## 4. 空泡、利用率和算术强度怎样报告

- 反馈等待期间 FMA/EXP/倒数流水可能正在运算。不能将 `feedback_wait` 说成空闲。
- `input_wait` 只证明本叶输入未到，需要结合上游阶段和 AXI 计数定位原因。
- `output_backpressure` 证明下游未接受，可能是计算单元，也可能是写回链路。
- PV issue rate = group issues / elapsed；lane eligibility = useful MAC lanes / slots。
  单 query 解码只有部分 query lane 有效，此项与流水等待是两个维度。
- PV 语义 MAC 数忽略数值是否恰好为零；按 1 MAC=2 FLOPs 得到 PV useful FLOPs。
- 当前 AXI 每 beat 32 bytes。可报告 `(Rbeats+Wbeats)*32` 的本接口载荷和带宽；
  这不包括主机 XDMA 上传、DRAM 物理开销，也不是整个 HBM 控制器的总流量。
- `2*PV_useful_MAC_lanes / AXI_payload_bytes` 只称为 **PV 部分计算强度**，
  不能当作包含 QK、softmax、scale、倒数的全算子 Roofline 点。

本版本还未统计 QK 阵列每 PE 的有效波前占用、跨 slice 加法有效 FLOPs、
各类流量的 Q/K/V 独立归因、能耗或完整事件 trace。first/last 时间戳只能给出锚点，
不能重建每个 tile 的完整甘特图。以上限制必须随报告交付。

## 5. 通用平台记录格式

各加速器适配到同一外层格式：schema/version、capability、source/bit/provenance、
明确 clock_hz/clock_source、window 定义、raw counters、units、exclusive groups、
overlap 说明、valid/partial/fault/overflow、主机边界开销。
平台通用的是这些语义字段和验证约束；不能强制不同数据流使用同一个“bubble”公式。

最小验收规则：busy+idle=elapsed；每个 stage 七类=elapsed；PV slots=16×issues；
useful lanes≤slots；已出现的相对事件在 [1,elapsed]；正常完成 descriptor=done；
无 fault/partial/overflow；跨 32-bit 读取一致。失败应保留 raw 数据并标无效。

软件 API、异常示例见 [Python 测量用法](device-metrics-client.md)。
复现验证和当前验收状态见 [实现验收记录](device-metrics-validation.md)。
