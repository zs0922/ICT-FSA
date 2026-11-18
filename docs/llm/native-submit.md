# 原生MMIO投递实验

本阶段保持A150 RTL、bitstream和逐字FIFO协议不变。增加显式可选的C循环，将缓存指令打包为不可变小端字节串；每次只做相同地址的volatile 32位写入，不使用memcpy写设备、不改变映射属性、不增加写宽度。反汇编确认循环内是一个32位mov存储，目标地址固定。默认仍使用Python路径。

## 验收结果

33项软件测试通过；两轮共120次FPGA attention调用、零回退；独立重读84份输出，与前轮相同输入的FPGA输出逐位一致。seq1024每次rawInst=70529、mxInst=12416、dmaInst=8320。seq16/64/128/256及模型的前轮输出已通过PyEasyFloat；seq1024仍仅有跨实现一致性证据。

|seq1024测试顺序|Python完整调用 ms|原生完整调用 ms|延迟下降|
|---|---:|---:|---:|
|Python→原生|14.083|9.786|30.5%|
|原生→Python|17.184|12.996|24.4%|

均为一次冷调用后5次热调用中位数，每次输入不同。两轮主机状态不同，不能挑选跨轮最快/最慢值计算加速比。第一轮seq1024投递13.441→9.089ms，硬件窗口13.444→9.095ms，mxBubble/execTime从73.69%降至58.99%。支持主机供给影响bubble的判断，但不能据此断言全部bubble都是FIFO空。

第一轮seq256为1.412→1.148ms；seq16约0.38ms基本不变，seq64反而0.431→0.601ms；微型模型3.327→3.046ms，存在明显主机抖动。保留为大序列可选优化，不宣称小模型普遍加速。

此前CPU四线程seq1024为6.812ms，本次原生路径9.786–12.996ms仍未超过它。该CPU数据不是本轮同步测量，仅作参考。原生循环减少Python供给成本，但仍有同样数量的PCIe MMIO写事务；下一阶段若要继续减少这部分，应单独实现板端指令缓冲/AXI burst取指并验证RTL。

## 编译与复跑

仅支持Linux小端x86-64。运行前沿用主README的设备身份确认、环境变量和依赖，不自动烧录。选择新的输出目录：

```bash
cd "$SRC"
mkdir "$WORK/native-runtime-02"
cc -O2 -std=c11 -shared -fPIC generators/fsa/python/native/queue_store.c \
  -o "$WORK/native-runtime-02/queue_store.so"
"$FSA_PYTHON" -m unittest discover -s tests -p test_native_queue.py -v
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
timeout --signal=TERM --kill-after=10s 600s \
  "$FSA_PYTHON" -u examples/llm/benchmark_submit.py \
  --runs "$WORK/results/plans-attention-01" "$WORK/results/plans-seq1024-01" "$WORK/results/plans-model-01" \
  --out "$WORK/results/native-submit-new" \
  --export "$EXPORT" --device "$DEVICE" --bdf "$BDF" \
  --loaded-confirmation "$CONFIRMATION" \
  --native-library "$WORK/native-runtime-02/queue_store.so"
```

反向顺序追加`--modes native python`并换新结果目录。输入来自前轮benchmark_plans保存的数组，不能跳过前置运行。
应用使用`FsaBackend(..., encoder="fast", native_library="/绝对路径/queue_store.so")`开启；省略native_library就是原Python投递，不静默降级。动态库在设备打开前校验，库哈希记录在benchmark manifest。
每1024个字仍检查期限，但不能中断阻塞中的PCIe存储，必须保留外部timeout；硬件异常后不得自动重试。

结果在151独立目录`ict-fsa-a150-llm-attempt01/results/native-submit-01`及`native-submit-reverse-01`。聚合数据见[native-submit-results.json](native-submit-results.json)。旧源码、构建和板测结果未修改。
