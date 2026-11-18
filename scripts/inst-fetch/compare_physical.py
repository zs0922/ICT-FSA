#!/usr/bin/env python3
"""Compare routed reports, keeping their exact hashes and acceptance limits."""
import argparse,hashlib,json,re
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True)
p.add_argument('--out',type=Path,required=True);a=p.parse_args()
def read(obj):
    t=obj/'report/timing.txt';u=obj/'report/utilization.txt'
    m=re.search(r'WNS\(ns\)[^\n]*\n\s*-+[^\n]*\n\s*([^\n]+)',t.read_text())
    if not m:raise ValueError(f'No global timing summary in {t}')
    row=m[1].split()
    if len(row)!=12:raise ValueError(f'Unexpected timing row {row}')
    top=next(line for line in u.read_text().splitlines() if re.match(r'\|\s*NM37FPGATestHarness\s*\|',line))
    fields=[x.strip() for x in top.split('|')[1:-1]]
    resources=dict(zip(('LUT','LogicLUT','LUTRAM','SRL','FF','RAMB36','RAMB18','URAM','DSP'),map(int,fields[2:])))
    return dict(path=str(obj.resolve()),report_sha256={str(f.name):hashlib.sha256(f.read_bytes()).hexdigest() for f in (t,u)},
                WNS=float(row[0]),WHS=float(row[4]),WPWS=float(row[8]),
                failing_endpoints=dict(setup=int(row[2]),hold=int(row[6]),pulse_width=int(row[10])),resources=resources)
b,c=map(read,(a.baseline,a.candidate));a.out.mkdir(parents=True,exist_ok=False)
(a.out/'comparison.json').write_text(json.dumps(dict(baseline=b,candidate=c),indent=2)+'\n')
lines=['# Routed comparison','','Timing/resource evidence only; no new board performance measurement.','',
       '|Metric|A150 reference|IFETCH candidate|Change|','|---|---:|---:|---:|']
for key in ('WNS','WHS','WPWS'):
    lines.append(f'|{key} (ns)|{b[key]:.3f}|{c[key]:.3f}|{c[key]-b[key]:+.3f}|')
for key in b['resources']:
    x,y=b['resources'][key],c['resources'][key];lines.append(f'|{key}|{x}|{y}|{y-x:+d}|')
passed=all(c[k]>=0 for k in ('WNS','WHS','WPWS')) and not any(c['failing_endpoints'].values())
lines+=['',f'Global timed-path and pulse-width summary passes: {passed}. CDC, exceptions and unconstrained paths require separate interpretation.']
(a.out/'comparison.md').write_text('\n'.join(lines)+'\n')
print(a.out/'comparison.md')
