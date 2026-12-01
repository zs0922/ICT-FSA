# FSA 与 FSA+ 学习入口

- [完整中文教程](FSA-and-FSA-plus.zh-CN.md)：19章，从attention数学、FPGA和原FSA讲到提频、标准模型后端、实际指标与能力边界。
- [离线浏览器版](FSA-and-FSA-plus.html)：带章节目录，图片已内嵌；单独复制HTML即可阅读正文和配图，可用浏览器打印为PDF。源码/报告链接需要对应仓库目录。
- [六张新配图总览](figures/contact-sheet.png)：另在正文引用一张已有SA01执行时序图。

初读顺序：1—5章理解计算；6—11章跟随数据经过软硬件；12—19章理解优化与证据。
本页对应2026-12-01的已审计状态，不把新MET1候选写成已上板，也不把历史IFETCH指标移用到SA01。

## 维护与复核

Markdown是正文来源；不要直接修改生成的HTML。已安装`matplotlib`与`markdown-it-py`的Python环境中：

```bash
python3 docs/guide/render_figures.py
python3 docs/guide/build_handbook.py
```

配图脚本默认使用`/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf`中文字体。
HTML构建器检查正文所有本地链接/图片是否存在，将图片内嵌，并输出
`FSA-and-FSA-plus.validation.json`中的内容哈希、检查数量和图片清单。
这些是文档检查，不会重新验证RTL或访问硬件。

`evidence/`保存少量不在本源码树中的历史报告原样快照，来源和SHA256见其`manifest.json`。
这些文件内部的旧路径/旧状态保持原意；不能当成当前SA01报告。其余源码和数据从正文链接到本仓库对应位置。

本次由三个独立只读审阅分别核对原始算法/阵列、优化历史、标准模型运行时，再集成修订。
未修改旧源码、构建结果或板测记录，未烧录、未进行新性能测量。
