#!/usr/bin/env python3
"""Render checked RTL simulation histograms and event anchors, never board claims."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'examples/standard_attention'))
from device_metrics import make_report, SNAPSHOT_VALID


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    records=[json.loads(s) for s in a.input.read_text().splitlines() if s.strip()]
    if not records: raise ValueError('empty input')
    for r in records:
        if r['evidence']!='Verilator RTL simulation, not board':
            raise ValueError('this renderer accepts labeled RTL simulation only')
        # One Hz is an explicit abstract simulation timebase; chart uses cycles
        # only and never exports a fictitious implemented board time.
        check=make_report(r['values'],status=SNAPSHOT_VALID,epoch=0,clock_hz=1,
                          provenance={'clock_source':'abstract RTL clock; no physical frequency'})
        if not check['status']['valid_complete_window']:
            raise ValueError(check['status']['invalid_reasons'])
    r=records[0];v=r['values'];elapsed=v[0]
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'svg.fonttype':'none','svg.hashsalt':'met1-simulated-v1'})
    fig,(ax,ts)=plt.subplots(2,1,figsize=(11.5,8.0),gridspec_kw={'height_ratios':[1.5,1]})
    fig.subplots_adjust(top=.75,bottom=.18,hspace=.7,left=.13,right=.97)
    fig.suptitle('MET1 observation validated on real attention RTL',fontsize=18,x=.13,ha='left',y=.97)
    fig.text(.13,.90,'SIMULATION ONLY | one 16x16 tile, head_dim=16, value_dim=16 | randomized AXI stalls',fontsize=10)
    colors=['#d7dce2','#237a9b','#d99a28','#7153a1','#c75747','#62a995','#1a1a1a']
    classes=['idle','progress','input wait','feedback wait','output backpressure','control','fault']
    units=['Scale / finalize','Online softmax','PV numerator','Normalize']
    for i,name in enumerate(units):
        left=0
        for j,(label,color) in enumerate(zip(classes,colors)):
            count=v[28+7*i+j];width=100*count/elapsed
            ax.barh(i,width,left=left,color=color,label=label if i==0 else None)
            if width>9:ax.text(left+width/2,i,str(count),ha='center',va='center',color='black' if j==0 else 'white',fontsize=10)
            left+=width
    ax.set_yticks(range(4),units);ax.invert_yaxis();ax.set_xlim(0,100)
    ax.set_xlabel(f'Share of {elapsed:,} sampled cycles; labels are cycle counts')
    fig.legend(*ax.get_legend_handles_labels(),ncol=4,loc='upper left',bbox_to_anchor=(.13,.86),frameon=False,fontsize=9)
    ax.spines[['top','right']].set_visible(False)
    events=[(60,'descriptor'),(68,'DOT accepted'),(62,'score accepted'),(63,'weight accepted'),
            (64,'numerator accepted'),(65,'output accepted'),(67,'last B'),(61,'done')]
    for i,(idx,label) in enumerate(events):
        x=v[idx];y=1 if i%2==0 else -1
        ts.plot([x,x],[0,y*.48],color='#8793a1',lw=.8)
        ts.scatter([x],[0],s=24,color='#237a9b')
        # Near-coincident end events use separate vertical levels.
        yy=y*(1.5 if i in (6,7) else .65)
        ts.annotate(f'{label}\n{x}',(x,0),xytext=(x,yy),ha='center',va='center',fontsize=8,
                    arrowprops={'arrowstyle':'-','color':'#8793a1','lw':.7})
    ts.axhline(0,color='#8793a1',lw=1);ts.set_xlim(0,elapsed+230);ts.set_ylim(-1.9,1.9)
    ts.set_yticks([]);ts.set_xlabel('Accepted-event offsets from START (DUT cycles)')
    ts.spines[['top','right','left']].set_visible(False)
    fig.text(.13,.04,'Stage histograms overlap; they are not a timeline or additive latency. Feedback wait may contain live arithmetic.\n'
             'PV: 256 group issues / 4,096 eligible MAC lanes. AXI: 2,048 read + 1,024 write bytes. No board speedup is claimed.',fontsize=9)
    a.out.mkdir(parents=True,exist_ok=True)
    for ext in ('svg','png'):
        target=a.out/f'met1-simulated-tile.{ext}'
        fig.savefig(target,dpi=160,metadata={'Date':None} if ext=='svg' else None)
        if ext=='svg':target.write_text('\n'.join(line.rstrip() for line in target.read_text().splitlines())+'\n')
    plt.close(fig)
    (a.out/'met1-simulated-tile.json').write_text(json.dumps(r,indent=2)+'\n')
    print(f'PASS: {len(records)} frozen simulation windows checked; rendered first tile')

if __name__=='__main__':main()
