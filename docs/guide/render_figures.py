#!/usr/bin/env python3
"""Rebuild static teaching diagrams; no simulated or projected performance curves."""
from pathlib import Path
import argparse
import os
import tempfile

os.environ.setdefault('MPLCONFIGDIR', str(Path(tempfile.gettempdir()) / 'fsa-guide-matplotlib'))

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle

FONT = '/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf'
font_manager.fontManager.addfont(FONT)
plt.rcParams.update({'font.family': ['DejaVu Sans', font_manager.FontProperties(fname=FONT).get_name()],
                     'font.size': 15, 'axes.unicode_minus': False, 'svg.fonttype': 'path'})
BG = '#F4F7FB'; INK = '#152B42'; MUTED = '#52677C'; BLUE = '#2463A6'
CYAN = '#087F8C'; GREEN = '#24845A'; ORANGE = '#B96719'; RED = '#B64C4C'
PALE = '#E7F0FA'; MINT = '#E5F3ED'; SAND = '#FFF1DF'; LINE = '#CBD7E4'


def canvas(title, subtitle):
    fig, ax = plt.subplots(figsize=(16, 9), dpi=110)
    fig.patch.set_facecolor(BG); ax.set_facecolor(BG)
    ax.set_xlim(0, 16); ax.set_ylim(0, 9); ax.axis('off')
    fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
    text(ax, .55, 8.48, title, size=24, weight='bold')
    text(ax, .57, 7.98, subtitle, size=14, color=MUTED)
    return fig, ax


def text(ax, x, y, s, size=16, color=INK, ha='left', va='center', weight='normal', **kw):
    return ax.text(x, y, s, fontsize=size, color=color, ha=ha, va=va,
                   fontweight=weight, linespacing=1.5, **kw)


def box(ax, x, y, w, h, s='', fill='white', edge=LINE, size=16, color=INK, **kw):
    p = FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.02,rounding_size=0.10',
                       linewidth=1.3, edgecolor=edge, facecolor=fill, **kw)
    ax.add_patch(p)
    if s: text(ax, x+w/2, y+h/2, s, size=size, color=color, ha='center')
    return p


def arrow(ax, p1, p2, color=BLUE, label=None, labelpos=None, style='-|>', lw=2.1, connection=None):
    props = dict(arrowstyle=style, mutation_scale=16, linewidth=lw, color=color,
                 shrinkA=2, shrinkB=2)
    if connection: props['connectionstyle'] = connection
    ax.add_patch(FancyArrowPatch(p1, p2, **props))
    if label:
        xy = labelpos or ((p1[0]+p2[0])/2, (p1[1]+p2[1])/2+.18)
        text(ax, *xy, label, size=13, color=color, ha='center')


def finish(fig, name, out):
    fig.savefig(out / f'{name}.png', dpi=110, facecolor=BG)
    svg = out / f'{name}.svg'
    fig.savefig(svg, facecolor=BG)
    svg.write_text('\n'.join(line.rstrip() for line in svg.read_text().splitlines()) + '\n')
    plt.close(fig)


def system(out):
    fig, ax = canvas('模型没有全部放进 FPGA：CPU 与 FSA+ 如何合作',
                     '当前 NM37 / SA01 的结构示意；蓝色为控制，绿色为张量数据。连接线表示逻辑关系，不按物理位置比例绘制。')
    box(ax, .55, 1.05, 4.55, 6.35, fill='white')
    box(ax, 5.85, 1.05, 9.6, 6.35, fill='#EDF3FA')
    text(ax, .8, 7.05, '主机：CPU 与主机内存', size=20, weight='bold')
    text(ax, 6.1, 7.05, 'NM37 板卡', size=20, weight='bold')
    box(ax, .95, 5.65, 3.75, .92, 'QKV 投影 / RoPE / MLP\nLM head / token 选择', fill=PALE, size=15)
    box(ax, .95, 3.95, 3.75, 1.13, 'Python 模型适配器\nattention 后端 / XDMA 驱动', fill=PALE, size=16)
    arrow(ax, (2.825,5.65), (2.825,5.08), label='Q / K / V', labelpos=(3.58,5.34), color=GREEN)
    arrow(ax, (1.55,5.08), (1.55,5.65), label='O', labelpos=(1.15,5.34), color=GREEN)
    box(ax, .95, 1.55, 3.75, 1.65, '主机 KV cache\n保存历史 K / V\n不等于板端持久驻留', fill=MINT, size=16)
    arrow(ax, (2.0,3.2), (2.0,3.95), color=GREEN)
    text(ax, 3.25, 3.55, '当前仍需\n上传历史块', size=12, color=GREEN, ha='center')
    box(ax, 6.3, 4.05, 2.35, 1.0, 'PCIe / XDMA\n主机访问入口', fill='white', size=16)
    arrow(ax, (4.7,4.68), (6.3,4.68), color=BLUE, label='PCIe', labelpos=(5.5,5.04))
    arrow(ax, (6.3,4.35), (4.7,4.35), color=GREEN)
    box(ax, 10.35, 3.4, 4.55, 2.8, 'SA01 attention 硬件\n\n16×16 QK 阵列\nscale / mask / softmax / PV\nnormalize / 控制器', fill=PALE, size=17)
    arrow(ax, (8.65,4.7), (10.35,4.7), color=BLUE, label='AXI-Lite', labelpos=(9.5,5.03))
    text(ax, 9.5, 4.24, '描述符、启动\n状态、完成', size=12, color=BLUE, ha='center')
    box(ax, 6.5, 1.5, 3.6, 1.25, '板端 HBM\n输入块 / 输出 / 工作区', fill=MINT, size=17)
    arrow(ax, (7.15,4.05), (7.15,2.75), color=GREEN, label='DMA 写入', labelpos=(6.62,3.35))
    arrow(ax, (8.35,2.75), (8.35,4.05), color=GREEN, label='DMA 读回', labelpos=(9.12,3.25))
    arrow(ax, (10.1,2.35), (12.0,3.4), color=GREEN, label='AXI 读 Q/K/V', labelpos=(11.8,2.6))
    arrow(ax, (13.4,3.4), (10.1,1.85), color=GREEN, label='AXI 写最终 O', labelpos=(13.4,1.95))
    text(ax, .75, .5, 'attention 的计算结果返回 CPU，继续本层剩余运算与下一层；当前不是 FPGA 独立运行整个 LLM。', size=16, weight='bold')
    finish(fig, '01-system', out)


def pipeline(out):
    fig, ax = canvas('延迟 3 拍，不一定意味着每 3 拍才能做一次',
                     '教学示意：每格为一个时钟周期；这里假设反馈结果在第 3 拍即可用于下一次输入，真实设计还须核对提交边界。')
    x0, cell = 3.35, 1.25
    for k in range(10):
        x = x0+k*cell
        ax.plot([x,x], [1.25,6.9], color=LINE, lw=.8, zorder=0)
        text(ax, x, 7.25, str(k), size=14, color=MUTED, ha='center')
    text(ax, .65, 7.25, '时钟边沿 / 拍', size=16)
    text(ax, .65, 6.5, '独立输入', size=20, weight='bold', color=BLUE)
    text(ax, .65, 5.75, 'A、B、C互不依赖\n每拍可启动一次\nII = 1', size=16)
    stages=['第 1 级','第 2 级','第 3 级']; cols=[BLUE,CYAN,GREEN]
    for row,(letter,start,y) in enumerate([('A',0,6.25),('B',1,5.35),('C',2,4.45)]):
        for k in range(3):
            box(ax, x0+(start+k)*cell+.035,y,cell-.07,.63, f'{letter} · {k+1}', fill=cols[row], edge=cols[row], color='white', size=16)
        end=x0+(start+3)*cell
        arrow(ax,(end,y+.32),(end+.6,y+.32),color=cols[row])
        text(ax,end+.68,y+.32,f'{letter} 结果',size=14,color=cols[row])
    text(ax, .65, 3.55, '依赖输入', size=20, weight='bold', color=ORANGE)
    text(ax, .65, 2.7, 'B 要使用 A 的结果\nC 要使用 B 的结果\n本例实际 II = 3', size=16)
    for letter,start,y in [('A',0,3.2),('B',3,2.3),('C',6,1.4)]:
        for k in range(3):
            box(ax,x0+(start+k)*cell+.035,y,cell-.07,.63,f'{letter} · {k+1}',fill=SAND,edge=ORANGE,size=16,color=ORANGE)
    arrow(ax,(x0+3*cell,3.48),(x0+3*cell,2.95),color=ORANGE)
    arrow(ax,(x0+6*cell,2.57),(x0+6*cell,2.05),color=ORANGE)
    text(ax, .65, .57, '提频：缩短每拍的时间。隐藏反馈等待：寻找可以交错执行的独立工作。这是两种不同优化。',size=16,weight='bold')
    finish(fig,'02-pipeline',out)


def attention(out):
    fig,ax=canvas('一条 query 的 attention：按相关程度对 V 加权',
                  '数学教学例子：假设缩放后的两个分数已给出；先不考虑浮点舍入、指数近似和 mask。')
    boxes=[(.75,'缩放后的分数 S','[ 0, ln(2) ]',PALE),
           (5.75,'求指数','[ 1, 2 ]',MINT),
           (10.75,'除以指数总和 3','P = [ 1/3, 2/3 ]',SAND)]
    for x,title,value,color in boxes:
        box(ax,x,5.4,4.5,1.55,fill=color)
        text(ax,x+2.25,6.5,title,size=17,ha='center',weight='bold')
        text(ax,x+2.25,5.92,value,size=23,ha='center')
    arrow(ax,(5.25,6.15),(5.75,6.15),color=GREEN)
    arrow(ax,(10.25,6.15),(10.75,6.15),color=GREEN)
    text(ax, 8.0, 4.85, 'softmax：权重非负，而且总和为 1',size=18,ha='center',color=GREEN)
    box(ax, .75,2.9,6.8,1.45,'第 1 个 V = [ 2, 0 ]\n权重 1/3  →  贡献 [ 2/3, 0 ]',fill=PALE,size=21)
    box(ax, 8.45,2.9,6.8,1.45,'第 2 个 V = [ 0, 3 ]\n权重 2/3  →  贡献 [ 0, 2 ]',fill=SAND,size=21)
    text(ax,8,3.62,'+',size=30,ha='center')
    arrow(ax,(4.15,2.9),(6.4,2.05),color=BLUE)
    arrow(ax,(11.85,2.9),(9.6,2.05),color=ORANGE)
    box(ax,4.7,1.15,6.6,.9,'输出 O = [ 2/3, 2 ]',fill=INK,edge=INK,color='white',size=25)
    text(ax,.75,.48,'大部分真实输入只是在重复这个操作：更多 query、更多 key、每个 V 的维度更长。',size=16)
    finish(fig,'03-attention',out)


def prefill(out):
    fig,ax=canvas('生成 4 个 token：1 次 prefill ＋ 3 次 decode',
                  '单层、单 attention head 的形状示意；d 是 Q/K 向量长度，dv 是 V 向量长度。')
    xs=[.65,4.55,8.45,12.35]; w=3.0
    titles=['prefill','decode 1','decode 2','decode 3']
    inputs=['输入提示词：128 tokens','输入刚生成的 T1','输入刚生成的 T2','输入刚生成的 T3']
    sizes=[128,129,130,131]
    for i,x in enumerate(xs):
        box(ax,x,6.5,w,.65,titles[i],fill=BLUE if i==0 else GREEN,edge=BLUE if i==0 else GREEN,color='white',size=21)
        text(ax,x+w/2,6.05,inputs[i],size=14,ha='center')
        q=128 if i==0 else 1
        box(ax,x,3.75,w,1.85,f'Q：{q} × d\nK：{sizes[i]} × d\nV：{sizes[i]} × dv',fill=PALE if i==0 else MINT,size=19)
        box(ax,x,2.65,w,.65,f'选出输出 T{i+1}',fill='white',size=18)
        arrow(ax,(x+w/2,3.75),(x+w/2,3.3),color=BLUE)
        if i<3:
            arrow(ax,(x+w,4.7),(xs[i+1],4.7),color=GREEN)
    box(ax,.65,1.03,14.7,1.05,fill='white')
    text(ax,.95,1.72,'CPU 的 KV cache：',size=18,weight='bold')
    text(ax,4.0,1.72,'128  →  129  →  130  →  131 个位置',size=20,color=GREEN)
    text(ax,.95,1.3,'每次只生成新位置的 K/V 并追加；当前 SA01 仍把所需历史块重新上传到板端。',size=15)
    text(ax,.7,.48,'最后生成的 T4 若不再继续预测，无需再输入一次模型。一次 decode 的 Q 长度是 1，KV 长度却持续增长。',size=15,weight='bold')
    finish(fig,'04-prefill-decode',out)


def compare(out):
    fig,ax=canvas('从原融合 FSA 到标准路径 SA01：复用方式发生了变化',
                  '计算分工示意，不是精确周期甘特图；SA01 是为先建立可验证标准语义而采用的实现路线。')
    box(ax,.55,4.4,14.9,3.0,fill='white')
    text(ax,.85,7.02,'原融合 FSA：同一阵列分时承担多种运算',size=20,weight='bold',color=BLUE)
    text(ax,.85,6.57,'概念顺序 →',size=14,color=MUTED)
    box(ax,2.55,5.32,9.05,1.08,fill=PALE,edge=BLUE)
    labels=['驻留 Q / QK','score 处理 / EXP2','指数权重 / PV']
    for i,s in enumerate(labels):
        text(ax,4.06+i*3.0,5.86,s,size=17,ha='center',color=BLUE)
        if i<2: arrow(ax,(5.15+i*3,5.86),(5.65+i*3,5.86),color=BLUE)
    text(ax,8,5.02,'同一片 16×16 阵列分时复用；驻留未归一化指数权重，最终由外部除以分母。',size=13.5,ha='center',color=BLUE)
    box(ax,12.0,5.25,2.95,1.25,'CMP（阵列边缘）\nACC / accRAM（外部）',fill=MINT,size=14)
    arrow(ax,(11.6,5.8),(12.0,5.8),color=GREEN,style='<->')
    text(ax,.85,4.65,'优点：复用算术与驻留数据；不同阶段紧密耦合，语义扩展需要同步调整调度和数值策略。',size=13,color=MUTED)

    box(ax,.55,.95,14.9,3.13,fill='white')
    text(ax,.85,3.7,'SA01：保留 QK 阵列，后接独立的标准后处理',size=20,weight='bold',color=GREEN)
    data=[(.9,2.65,'16×16\nQK 阵列',PALE,BLUE),
          (4.02,2.2,'FP32 跨片累加\nscale / mask',MINT,GREEN),
          (6.72,2.2,'online softmax\n维护 m / l',MINT,GREEN),
          (9.42,2.2,'16 路 FP32 PV\n维护 o',MINT,GREEN),
          (12.12,2.45,'normalize\n最终 O = o / l',MINT,GREEN)]
    for x,w,s,fill,edge in data: box(ax,x,1.93,w,1.12,s,fill=fill,edge=edge,size=16)
    for i in range(4):
        x,w,*_=data[i]; nx=data[i+1][0]
        arrow(ax,(x+w,2.49),(nx,2.49),color=GREEN)
    text(ax,8,1.37,'d64 分 4 个维度片、d128 分 8 片；完整 score 合并后才进入 softmax。',size=15,ha='center')
    text(ax,.7,.43,'独立模块更容易逐项验证，但会增加算术/状态资源与调度等待；不证明原融合路线无法支持标准模型。',size=15,weight='bold')
    finish(fig,'05-fsa-vs-plus',out)


def bottlenecks(out):
    fig,ax=canvas('先分清时间花在哪里，再决定优化哪一层',
                  '实测：Llama-3.2-1B-Instruct，128 输入 / 128 输出，native 提交，10 次正式请求均值；单位：秒。')
    vals=[38.867,58.870,47.078,162.518,6.765,52.078,54.694]
    names=['准备','上传','控制提交','等待 / 轮询','下载','head 内其他','head 外部']
    colors=[BLUE,CYAN,'#8662A6',ORANGE,'#5D9B65','#758BA5','#AFBBC8']
    start=.75; width=14.5; total=420.869
    for v,c in zip(vals,colors):
        bw=width*v/sum(vals)
        ax.add_patch(Rectangle((start,6.6),bw,.53,facecolor=c,edgecolor='white',linewidth=1))
        start+=bw
    text(ax,.75,7.45,'完整请求均值：420.869 s',size=21,weight='bold')
    text(ax,15.25,7.45,'仅分段计时；没有推算硬件 bubble',size=14,color=MUTED,ha='right')
    for i,(n,v,c) in enumerate(zip(names,vals,colors)):
        col=i%4; row=i//4; x=.85+col*3.83; y=6.05-row*.55
        ax.add_patch(Rectangle((x,y-.09),.16,.18,facecolor=c,edgecolor='none'))
        text(ax,x+.25,y,f'{n}  {v:.3f}',size=15)
    text(ax,15.2,5.45,'分项显示舍入后总和相差 0.001 s',size=11,color=MUTED,ha='right')
    box(ax,.75,4.35,14.5,.7,'“等待”同时包含设备响应、主机轮询和调度，不能把 162.518 s 全当成纯硬件计算。',fill=SAND,edge=ORANGE,size=16,color=ORANGE)
    mechanisms=[(.75,3.0,3.38,'主机打包 / 计划复用','减少重复准备',BLUE),
                (4.52,3.0,3.38,'KV 驻留 / 共享','减少重复上传',CYAN),
                (8.29,3.0,3.38,'批量描述符 / 完成通知','减少提交和往返', '#8662A6'),
                (12.06,3.0,3.19,'状态交错 / 提前准备','隐藏设备内部等待',GREEN)]
    for x,y,w,title,desc,c in mechanisms:
        box(ax,x,y,w,.98,fill='white',edge=c)
        text(ax,x+w/2,y+.65,title,size=15,ha='center',color=c,weight='bold')
        text(ax,x+w/2,y+.26,desc,size=14,ha='center')
        arrow(ax,(x+w/2,4.3),(x+w/2,y+.98),color=c,lw=1.5)
    box(ax,.75,1.35,14.5,1.14,fill=PALE,edge=BLUE)
    text(ax,1.0,2.1,'需要设备计数器回答：',size=17,weight='bold',color=BLUE)
    text(ax,1.0,1.68,'没有任务？输入还没来？等算术反馈？输出被挡住？ → 分别测量，再逐项做 A/B。',size=17)
    text(ax,.75,.62,'下方机制是优化方向，不是已测收益；数据搬运和计算可能重叠，不能把消除某一阶段当成等比例端到端加速。',size=14,color=MUTED)
    finish(fig,'06-bottlenecks',out)


def contact_sheet(out):
    from PIL import Image, ImageOps, ImageDraw
    files=sorted(out.glob('0[1-6]-*.png'))
    thumbs=[]
    for f in files:
        im=Image.open(f).convert('RGB'); im.thumbnail((880,495))
        pane=Image.new('RGB',(900,535),'#E0E8F0')
        pane.paste(im,((900-im.width)//2,25))
        ImageDraw.Draw(pane).text((12,8),f.name,fill='#152B42')
        thumbs.append(pane)
    sheet=Image.new('RGB',(1800,1605),'white')
    for i,im in enumerate(thumbs): sheet.paste(im,((i%2)*900,(i//2)*535))
    sheet.save(out/'contact-sheet.png')


def main():
    p=argparse.ArgumentParser(); p.add_argument('--out',type=Path,default=Path(__file__).parent/'figures')
    a=p.parse_args(); a.out.mkdir(parents=True,exist_ok=True)
    for fn in [system,pipeline,attention,prefill,compare,bottlenecks]: fn(a.out)
    contact_sheet(a.out)
    print(a.out.resolve())


if __name__=='__main__': main()
