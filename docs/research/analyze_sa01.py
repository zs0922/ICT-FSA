#!/usr/bin/env python3
"""Reproduce SA01 structural analysis, not a hardware performance benchmark.

Reads archived reports only. Requires matplotlib; never opens FPGA devices.
FLOP counts cover useful QK/PV products (FMA=2), not softmax/rescaling.
Byte counts are application payload, not PCIe packets or HBM bus transactions.
"""
import csv
import gzip
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
EVIDENCE = ROOT / "docs/standard-attention/evidence"
OUT = HERE / "figures"
OUT.mkdir(exist_ok=True)
for candidate in ("/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
                  "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
    if Path(candidate).is_file():
        font_manager.fontManager.addfont(candidate)
        plt.rcParams["font.family"] = ["DejaVu Sans", font_manager.FontProperties(fname=candidate).get_name()]
        break
else:
    raise SystemExit("Install a CJK plotting font (Droid Sans Fallback or Noto Sans CJK).")
plt.rcParams.update({"font.size": 10, "axes.unicode_minus": False,
                     "svg.hashsalt": "sa01-20261201"})
COLORS = ["#2878b5", "#67a9cf", "#8c78ad", "#43a27c", "#e89b32", "#cf6479"]


def save(fig, name):
    fig.savefig(OUT / (name + ".png"), dpi=160, bbox_inches="tight")
    svg = OUT / (name + ".svg")
    fig.savefig(svg, bbox_inches="tight", metadata={"Date": None})
    # Matplotlib emits trailing spaces in path attributes; canonicalize text.
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text().splitlines()) + "\n")
    plt.close(fig)


def payload_model(label, query_length, kv_length, d=64, dv=64, *, causal=False, query_start=0):
    """Current serial single-head scheduler, with causal-prefix tile pruning."""
    jobs = pairs = 0
    qtiles = (query_length + 15) // 16
    for qi in range(0, query_length, 16):
        q = min(16, query_length - qi)
        end = min(kv_length, query_start + qi + q) if causal else kv_length
        jobs += max(1, (end + 15) // 16)
        pairs += sum(min(kv_length, query_start + qi + r + 1) for r in range(q)) if causal else q * kv_length
    upload = jobs * (64 * d + 64 * dv)
    download = qtiles * 64 * dv
    useful_flops = 2 * pairs * (d + dv)
    # A denominator for mapping efficiency, NOT a measurement of toggling/work.
    padded_slot_flops = jobs * 2 * 16 * 16 * (d + dv)
    return dict(case=label, q=query_length, k=kv_length, d=d, dv=dv,
                causal=causal, query_start=query_start, tiles=jobs,
                useful_qk_pv_flops=useful_flops, padded_qk_pv_slot_flops=padded_slot_flops,
                semantic_slot_fraction=useful_flops / padded_slot_flops,
                upload_payload_bytes=upload, download_payload_bytes=download,
                host_payload_ai=useful_flops / (upload + download),
                aggregate_hbm_payload_ai=useful_flops / (2 * (upload + download)))


export = json.loads((EVIDENCE / "pv-bank-swap-bitstream-export/experiment.json").read_text())
assert export["source_commit"] == "fa8d586c533398c2ed31a66bf5ef022d1d6d5975"
report = gzip.decompress((EVIDENCE / "pv-bank-swap-bitstream-export/utilization.txt.gz").read_bytes()).decode()


def resource(label):
    for line in report.splitlines():
        fields = [x.strip() for x in line.split("|")]
        if len(fields) >= 7 and fields[1].rstrip("*").strip() == label:
            return {"used": int(fields[2]), "available": int(fields[4]), "percent": float(fields[5])}
    raise ValueError(f"resource row missing: {label}")


resources = {name: resource(name) for name in ("CLB LUTs", "CLB Registers", "DSPs", "RAMB36/FIFO", "URAM")}
dsp = [256, 32, 32, 128, 32, 34]
assert sum(dsp) == resources["DSPs"]["used"] == 514
cases = [payload_model("完整单tile", 16, 16), payload_model("16 query / KV1024", 16, 1024),
         payload_model("decode 1 query / KV1024", 1, 1024, causal=True, query_start=1023),
         payload_model("causal prefill 1024", 1024, 1024, causal=True)]
assert cases[2]["tiles"] == 64 and cases[3]["tiles"] == 2080
assert cases[3]["useful_qk_pv_flops"] == 2 * (1024 * 1025 // 2) * 128
assert abs(cases[1]["host_payload_ai"] / cases[2]["host_payload_ai"] - 16) < 1e-12
assert cases[0]["host_payload_ai"] == 16 / 3
with (OUT / "sa01-arithmetic-intensity.csv").open("w") as f:
    w = csv.DictWriter(f, fieldnames=list(cases[0]), lineterminator="\n")
    w.writeheader(); w.writerows(cases)

cycles = [dict(d=d, dv=d, example="equal QK and value dimensions", softmax_arithmetic_cycles=17 * 14, pv_arithmetic_cycles=85 * d,
               pv_local_nonfinal_cycles_excluding_weights_begin=88 * d,
               normalize_product_cycles=5 * d) for d in (16, 64, 128)]
measurements = json.loads((EVIDENCE / "native-matrix01/review.json").read_text())
sample = next(r for r in measurements["rows"] if r["input_tokens"] == r["output_tokens"] == 128
              and r["submit_mode"] == "native" and r["backend"] == "FPGA+CPU")
sources = ["prototypes/standard_attention/autonomous_attention.sv",
           "prototypes/standard_attention/controller_attention.sv",
           "prototypes/standard_attention/memory_controller_attention.sv",
           "prototypes/standard_attention/score_finalize.sv",
           "prototypes/standard_attention/online_softmax.sv",
           "prototypes/standard_attention/pv_accumulate.sv",
           "prototypes/standard_attention/normalize.sv",
           "prototypes/standard_attention/GenerateControllerAttention.scala",
           "examples/standard_attention/backend.py",
           "examples/standard_attention/qk_layout.py",
           "examples/standard_attention/value_layout.py",
           "docs/standard-attention/evidence/pv-bank-swap-bitstream-export/experiment.json",
           "docs/standard-attention/evidence/pv-bank-swap-bitstream-export/utilization.txt.gz",
           "docs/standard-attention/evidence/pv-bank-swap-routed-timing/post_synth_utilization.txt.gz",
           "docs/standard-attention/evidence/pv-bank-swap-routed-timing/timing.txt.gz",
           "docs/standard-attention/evidence/pv-bank-swap-routed-timing/global_max_top100.txt.gz",
           "docs/standard-attention/evidence/native-matrix01/review.json"]
summary = dict(hardware_commit=export["source_commit"], bit_sha256=export["bitstream_sha256"],
               clock_mhz=export["clock_mhz"], evidence_kind="archived routed resources + RTL/payload derivations; no new device measurement",
               resources_routed_whole_board=resources,
               dsp_synthesis_by_stage=dict(zip(["qk_mesh", "cross_slice_add", "score_finalize", "online_softmax", "pv", "normalize"], dsp)),
               cycle_derivations=cycles, arithmetic_intensity=cases,
               reciprocal_cycles=dict(valid16=912, valid1=72),
               assumptions=["d=dv=64 in payload examples; single head",
                            "FMA=2 useful QK/PV FLOPs; excludes softmax/rescale/normalization",
                            "Input payload is uploaded and then read by core; final output is written and downloaded",
                            "Aggregate HBM payload counts both copies, excludes protocol/ECC/refresh and memory internal traffic",
                            "Only last KV tile normalizes/downloads; no KV hardware residency across calls",
                            "No phase cycle counter or measured bubble histogram exists in current SA01 ABI"],
               source_sha256={s: hashlib.sha256((ROOT / s).read_bytes()).hexdigest() for s in sources})
(OUT / "sa01-analysis.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")

# Figure 1: physical dataflow and arithmetic inventory. Not floorplan or scale.
fig, ax = plt.subplots(figsize=(16, 6.2)); ax.set(xlim=(0, 16), ylim=(0, 6)); ax.axis("off")
ax.set_title("当前 SA01：QK 阵列 + 独立 FP32 后处理（结构示意）", fontsize=17, pad=15)


def box(x, y, width, height, text, color):
    ax.add_patch(FancyBboxPatch((x, y), width, height, boxstyle="round,pad=0.04", fc=color, ec="white", lw=1.5))
    ax.text(x + width / 2, y + height / 2, text, ha="center", va="center", fontsize=11, color="white")


def arrow(a, b, color="#445566", style="-"):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=13, color=color, ls=style, lw=1.6))


box(.25, 4.35, 4.1, 1.0, "CPU：打包 / 上传 / descriptor\n等待、ACK；每个 Q head 逐 tile 调度", "#4f6076")
box(5.25, 4.35, 4, 1.0, "HBM 工作区：QK / V / O\nQK 先读完；V 可并行预取", "#4f6076")
arrow((4.4, 4.85), (5.2, 4.85)); ax.text(4.8, 5.1, "PCIe", ha="center")
names = ["QK 阵列\n256 PE\n256 DSP", "跨维度片累加\n16 FP32 add\n32 DSP", "scale / mask / max\n16 scale lanes\n32 DSP", "online softmax\n16 组算术\n128 DSP", "PV\n16 FP32 FMA\n32 DSP", "末 tile 归一化\n1 reciprocal + 16 mul\n34 DSP"]
for i, (name, c) in enumerate(zip(names, COLORS)):
    x = .25 + i * 2.62
    box(x, 2, 2.35, 1.35, name, c)
    if i < 5: arrow((x + 2.35, 2.67), (x + 2.62, 2.67))
arrow((5.7, 4.35), (1.4, 3.4)); ax.text(2.2, 3.9, "Q/K → scratchpad", fontsize=10)
arrow((8.7, 4.35), (11.9, 3.4), COLORS[4], "--"); ax.text(10, 4.15, "V 预取 / 缓冲", fontsize=10)
arrow((14.6, 3.4), (9.3, 4.8)); ax.text(12.2, 4.65, "O 写回 / CPU 读回", fontsize=10)
ax.text(.4, 1.35, "原融合链：score 经 CMP 回驻 PE → PE 内 EXP / P 驻留 → 同阵列 PV → accumulator", fontsize=12)
ax.text(.4, .85, "当前绕过原 CMP / accumulator 路径；P、V 保留 FP32。单活动 tile，尚无跨 tile 运算重叠。", fontsize=12)
ax.text(.4, .3, "DSP 为同版本综合层级归因：256+32+32+128+32+34=514；并非 514 个等价 FMA。", fontsize=10, color="#555555")
save(fig, "sa01-dataflow")

# Figure 2: qualitative job timeline and exact derived recurrence schedule.
fig, axes = plt.subplots(3, 1, figsize=(15, 10.3), gridspec_kw={"height_ratios": [2.1, 1, 1.35]})
ax = axes[0]
rows = ["主机", "QK 读 / 计算", "V 预取", "scale / softmax", "PV", "归一化 / 写回"]
bars = [(0, 0, 1.8, "上传", "#8a96a8"), (0, 1.9, .7, "START", "#4f6076"),
        (0, 2.7, 8.4, "等待 / 轮询（不等于设备纯计算）", "#d8dfe7"), (0, 11.2, .7, "ACK", "#4f6076"),
        (1, 2.7, 1.2, "QK 全量读入", "#67a9cf"), (1, 4, 1.7, "LOAD / DOT × d/16", COLORS[0]),
        (2, 4, 2, "V 读入缓冲（可能更长）", "#67a9cf"),
        (3, 5.8, 1.7, "scale → softmax", COLORS[3]),
        (4, 7.6, 2, "权重接收 → PV 递推", COLORS[4]),
        (5, 9.7, 1.3, "倒数 / 产品 / 写回", COLORS[5])]
for row, start, width, label, c in bars:
    ax.barh(row, width, left=start, height=.55, color=c)
    ax.text(start+width/2, row, label, ha="center", va="center", fontsize=9, color="black")
ax.set(yticks=range(6), yticklabels=rows, xlim=(0, 12.2), xticks=[])
ax.invert_yaxis(); ax.set_title("A. 单个末 KV tile 的执行顺序 / 重叠关系示意（横向宽度不代表周期）", loc="left", fontsize=13)
ax.text(.02, -.16, "同 tile 的发送与接收可重叠；非末 tile 不归一化、不写回 O；下一 tile 等本 tile 完成。", transform=ax.transAxes, fontsize=10)
ax = axes[1]
labels = ["锁存\n操作数", "等反馈", "等反馈", "锁存\n结果", "校验\n提交"]
for i in range(10):
    c = COLORS[4] if i % 5 == 0 else ("#9dc9b4" if i % 5 == 4 else "#e4e9ed")
    ax.add_patch(Rectangle((i, .15), .96, .7, fc=c, ec="white"))
    ax.text(i+.48, .5, labels[i % 5], ha="center", va="center", fontsize=10)
    ax.text(i+.48, .02, str(i), ha="center", va="center", fontsize=10)
ax.set(xlim=(-.1, 10), ylim=(-.15, 1.12)); ax.axis("off")
ax.set_title("B. PV 连续两个依赖操作：每 5 拍引入一次新的依赖操作（RTL 推导）", loc="left", fontsize=13)
ax = axes[2]
values = [85*16, 85*64, 85*128]
ax.barh([0, 1, 2], values, color=COLORS[4], height=.58)
for i, value in enumerate(values):
    ax.text(value+120, i, f"{value:,} 拍 = {value/150:.2f} μs", va="center", fontsize=10)
ax.set(yticks=[0, 1, 2], yticklabels=["d_v=16", "d_v=64", "d_v=128"], xlim=(0, 14000), xlabel="周期（仅 PV 算术，不含 V 接收、输出、主机、QK 等）")
ax.invert_yaxis(); ax.set_title("C. 每 KV tile 的 PV：d_v × (1 次 SCALE + 16 次 ACCUM) × 5 拍，150 MHz", loc="left", fontsize=13)
fig.tight_layout(h_pad=2.3); save(fig, "sa01-schedule")

# Figure 3: payload-level arithmetic intensity and already measured host stages.
fig, axes = plt.subplots(1, 2, figsize=(15, 5.5))
ax = axes[0]
for i, case in enumerate(cases):
    ax.barh(i, case["host_payload_ai"], color=COLORS[i], height=.58)
    ax.text(case["host_payload_ai"]+.1, i, f'{case["host_payload_ai"]:.3f}', va="center")
ax.set(yticks=range(4), yticklabels=[x["case"] for x in cases], xlim=(0, 9), xlabel="有效 QK+PV FLOP / 主机数据载荷 byte")
ax.invert_yaxis(); ax.set_title("A. 当前打包/调度，d=d_v=64（结构推导）", fontsize=12)
ax.text(0, -.2, "含最后 O 读回；不含 softmax FLOP、MMIO/TLP 开销。\n不是实测带宽，也不是板端 KV 驻留方案。", transform=ax.transAxes, fontsize=10)
ax = axes[1]
keys = ["prepare_seconds", "upload_seconds", "control_submit_seconds", "control_wait_seconds", "download_seconds", "head_other_seconds", "outside_heads_seconds"]
names = ["准备", "上传", "控制提交", "等待", "下载", "head 其他", "head 外部"]
for i, key in enumerate(keys):
    value = sample["stages_mean_s"][key]
    ax.barh(i, value, height=.58, color="#e89b32" if key=="control_wait_seconds" else "#67a9cf")
    ax.text(value+2, i, f"{value:.2f}s", va="center", fontsize=10)
assert abs(sum(sample["stages_mean_s"][x] for x in keys) - sample["request_mean_s"]) < 1e-6
ax.set(yticks=range(7), yticklabels=names, xlim=(0, 205), xlabel="10 次正式请求的阶段均值（秒）")
ax.invert_yaxis(); ax.set_title("B. 已有板测：Llama 128入/128出，native", fontsize=12)
ax.text(0, -.2, "请求均值 420.87s；等待含轮询和响应。\n不能用此图求设备 bubble 或纯硬件计算时长。", transform=ax.transAxes, fontsize=10)
fig.tight_layout(w_pad=2.5); save(fig, "sa01-intensity-host")

# Figure 4: real STA report values; not execution times.
fig, ax = plt.subplots(figsize=(12, 3.6))
logic, route = [0.078, 0.201], [3.592, 6.166]
ax.barh([0, 1], logic, color="#8c78ad", label="逻辑延迟")
ax.barh([0, 1], route, left=logic, color="#e89b32", label="布线延迟")
for i, (l, r) in enumerate(zip(logic, route)):
    ax.text(l+r+.12, i, f"{l+r:.3f} ns；布线 {100*r/(l+r):.2f}%", va="center")
ax.set(yticks=[0, 1], yticklabels=["整板最差 Recovery\nAPB100 → DUT150 reset", "DUT 最差 Setup\nreset → PE valid"], xlim=(0, 8.7), xlabel="数据路径延迟（ns）；Slack 还含时钟、uncertainty 等项")
ax.invert_yaxis(); ax.legend(loc="lower right")
ax.set_title("实际布局布线 STA：整板 WNS +0.012ns；DUT 组 +0.040ns", fontsize=14)
fig.tight_layout(); save(fig, "sa01-static-timing")
print("Generated four PNG/SVG figures, arithmetic-intensity CSV and analysis JSON.")
print("Evidence: archived resources/host timings; derived scheduling/payload costs; no new board measurements.")
