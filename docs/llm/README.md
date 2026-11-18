# A150 独立 attention 后端与微型模型

本分支 codex/a150-llm-backend 基于固定 A150/APB100
1e07e6b09422435ce2914cbbb8a34bf793df708b。没有RTL变动，不重新生成bitstream。
[兼容性审计](compatibility.md) · [实现与计时](architecture.md) · [验证记录](results.md) · [主机优化与复跑](host-optimization.md) · [CPU对照](cpu-comparison.md) · [原生投递优化](native-submit.md)

**当前模型是随机权重、非因果Transformer编码器，不是自回归LLM，不生成文本。**
它包括token embedding、位置编码、2层2头attention、投影、MLP和分类头，
head_dim=16。FPGA路径只执行attention，每次forward应完成4次FPGA调用。
软件验证后，用户确认A150加载并授权设备访问；现已完成attention和模型板测，见[板测报告](board-results.md)。

## 建立独立源码与环境

本分支目前只做本地提交，尚未push；远端git clone无法获取这些新提交。
可由开发机器生成bundle，再传到目标服务器（下文路径均为示例）：

    git -C /开发机器/独立源码 bundle create /tmp/a150-llm.bundle codex/a150-llm-backend
    scp -P 2222 /tmp/a150-llm.bundle zhangsi@10.128.157.151:/home/zhangsi/ICT-FSA/

目标机器选择一个不存在的新工作目录；不要在交互shell中设置set -e：

    export WORK="$HOME/ICT-FSA/ict-fsa-a150-llm-attempt02"
    mkdir "$WORK"
    git clone --branch codex/a150-llm-backend "$HOME/ICT-FSA/a150-llm.bundle" "$WORK/source"
    export SRC="$WORK/source"
    mkdir "$WORK/results"
    cd "$SRC"
    git rev-parse HEAD
    git merge-base --is-ancestor 1e07e6b09422435ce2914cbbb8a34bf793df708b HEAD

安装只需Python运行环境，不需要Vivado、GCC或硬件build：

    export UV_CACHE_DIR="$HOME/.cache/uv"
    uv python install 3.13
    uv sync --frozen --python 3.13 --project "$SRC/generators/fsa/python"
    export FSA_PYTHON="$SRC/generators/fsa/python/.venv/bin/python"

FSA锁文件会安装本地easyfloat。若setuptools下载超时，可在同一条uv sync命令前加
UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple 重试；不要删锁文件。
使用已有解释器作为临时离线运行环境时，必须记录解释器路径和依赖版本。
运行器优先导入本工作区的FSA/easyfloat源码，不需要修改历史venv。

## 纯软件验证，不访问FPGA

    cd "$SRC"
    export OMP_NUM_THREADS=1
    export MKL_NUM_THREADS=1
    "$FSA_PYTHON" -m unittest discover -s tests -p test_attention_backend.py -v

    "$FSA_PYTHON" examples/llm/run.py --backend easyfloat --task attention       --out "$WORK/results/attention-easyfloat-01" --repeats 5
    "$FSA_PYTHON" examples/llm/run.py --backend torch --task attention       --out "$WORK/results/attention-torch-01" --repeats 5

    "$FSA_PYTHON" examples/llm/run.py --backend easyfloat --task model       --out "$WORK/results/model-easyfloat-01" --repeats 5
    "$FSA_PYTHON" examples/llm/run.py --backend torch --task model       --out "$WORK/results/model-torch-01" --repeats 5

attention覆盖16/32/64/128/256，以及Q16/KV32、Q32/KV16和再次Q16/KV16。
每个case预热一次再测5次。严格拒绝mask、causal、非16倍数、d不为16、
非FP16、非连续或非有限输入；不自动padding、不回退。
Torch参考用FP32计算、FP16量化输入，和旧main.py的FP16 Torch输出口径不同。

## FPGA验证（已完成一次验收；复跑前重新确认加载身份）

不要自动烧录。操作者确认板上加载固定A150 bit，并确认没有其他程序访问板卡后：

    ls -l /dev/xdma*_user
    for NODE in /sys/class/xdma/*_user/device; do
      printf '%s -> ' "$NODE"
      readlink -f "$NODE"
    done
    export EXPORT="$HOME/ICT-FSA/ict-fsa-nm37-A150-attempt01/bits-attempt01"
    (cd "$EXPORT" && sha256sum -c SHA256SUMS)

设备编号不固定。本次优化验收重新确认 xdma0 对应 0000:18:00.0；复跑时仍需检查，不能仅复用历史编号。
根据实际映射设置DEVICE/BDF，以下为占位值，必须替换：

    export DEVICE=xdmaN
    export BDF=0000:BB:DD.F
    export CONFIRMATION="填写实际GUI烧录时间、A150文件身份和操作者确认"

固定bit哈希：
773f587557a285933fd11440824e1dd30bdde7602db2bf4e5a0d91ee17020b11。
配套配置哈希：
d8c3330d60ee335601401365e6fa4de774b53bb099dccc0afd464048b262a6ba。
程序会检查文件哈希、profile、基线commit和设备映射，但不能读回硬件构建身份。

先做attention验证，通过后再跑模型；每条命令用新的结果目录：

    sudo timeout --signal=TERM --kill-after=10s 7200s       "$FSA_PYTHON" -u examples/llm/run.py --backend fpga --task attention       --export "$EXPORT" --device "$DEVICE" --bdf "$BDF"       --loaded-confirmation "$CONFIRMATION"       --out "$WORK/results/attention-fpga-01" --repeats 5

    sudo timeout --signal=TERM --kill-after=10s 7200s       "$FSA_PYTHON" -u examples/llm/run.py --backend fpga --task model       --export "$EXPORT" --device "$DEVICE" --bdf "$BDF"       --loaded-confirmation "$CONFIRMATION"       --out "$WORK/results/model-fpga-01" --repeats 5

严格FPGA数值标准是和PyEasyFloat逐位一致，错误时停止并保存数组，不改成宽松阈值。
模型预热+5次forward应有24次已完成FPGA调用、0次回退。attention应有48次。
软件参考的fpga_calls始终为0，不能作为FPGA参与证据。
已完成的运行见board-results.md；复跑需换新的结果目录，仍应重新确认加载身份。

## 读结果与恢复

每次运行建立新目录；manifest.json保存源码commit/dirty、环境、语义、调用次数、
每次耗时与计数器。attention保存输入、actual、PyEasyFloat/Torch参考与metrics；
模型保存tokens、权重、各层各头输入输出、logits及同输入参考。
easyfloat/fpga的passed表示逐位标准满足；torch的completed只表示测量完成，
不代表满足事后选择的容差。Torch误差不设置为硬件验收阈值。

timing_summary给出预热后5次的中位数、最小、最大；软件参考计算在计时外。
逐层trace收集仍包含在模型forward计时内，报告必须保留此口径。

异常后保留目录和日志，换新目录重试。硬件异常将当前后端标为不可继续使用；
不会自动复位或烧录。先检查设备状态、驱动及占用，不能直接假设重新打开就恢复。
外部timeout终止可能留下status=started，应作为未完成，不能手动改passed。

## 在自己的Python程序中使用

先让解释器找到本工作区源码：

    export PYTHONPATH="$SRC/generators/fsa/python:$SRC/generators/easyfloat"

接口示例（仅在确认板卡后执行）：

    import numpy as np
    from fsa.attention_backend import FsaBackend

    with FsaBackend(export=export_dir, device=device, bdf=bdf,
                    loaded_confirmation=operator_record) as backend:
        q = np.zeros((16, 16), dtype=np.float16)
        k = np.zeros((32, 16), dtype=np.float16)
        v = np.ones((32, 16), dtype=np.float16)
        output = backend.attention(q, k, v, causal=False)
        # 可连续调用；不要在此期间并发使用legacy F.init或其他板测程序。
        print(output.shape, backend.fpga_calls, backend.records[-1])

所有模式均不静默回退；causal=True会立即报错，不会执行错误的无mask attention。
