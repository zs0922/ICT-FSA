#!/usr/bin/env python3
"""Summarize isolated synthesis reports; no frequency qualification."""
from pathlib import Path
import json,re,sys,collections
out=Path(sys.argv[1]);rows=[]
for variant in ('baseline','n4'):
    text=(out/variant/'utilization.txt').read_text()
    def value(label):
        m=re.search(r'^\|\s*'+re.escape(label)+r'\s*\|\s*([\d.]+)\s*\|',text,re.M)
        if not m:raise ValueError('Missing metric '+label)
        return float(m[1]) if '.' in m[1] else int(m[1])
    memories=collections.Counter()
    for line in (out/variant/'memory-cells.tsv').read_text().splitlines()[1:]:
        name,ref=line.split('\t');group='other'
        for bank in ('bank0','bank1','weights','keeps','values','accumulators'):
            if name.startswith(bank):group=bank;break
        memories[(group,ref)]+=1
    rows.append(dict(variant=variant,LUT=value('CLB LUTs*'),logic_LUT=value('LUT as Logic'),
        LUT_memory=value('LUT as Memory'),FF=value('CLB Registers'),DSP=value('DSPs'),
        BRAM_tiles=value('Block RAM Tile'),memory_cells=[dict(group=g,ref=r,count=n)
        for (g,r),n in sorted(memories.items())]))
result=dict(scope='OOC synthesis only, no placement/routing or IO timing acceptance',
    part='xcvu37p_CIV-fsvh2892-2L-e',requested_clock_ns=6.667,rows=rows,
    delta_n4_minus_baseline={k:rows[1][k]-rows[0][k] for k in ('LUT','logic_LUT','LUT_memory','FF','DSP','BRAM_tiles')})
(out/'resource-comparison.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
