#!/usr/bin/env python3
"""Check three actual RTL test logs, not schedule-model output."""
import json
import re
import sys
from pathlib import Path
out=Path(sys.argv[1])
rows=[]
for n in (0,1,4):
    log=(out/f'test{n}.log').read_text()
    m=re.search(r'PASS: PV isolated legal A/B tiles=(\d+) words=(\d+) stalls=(\d+) cycles=(\d+) digest=([0-9a-f]+)',log)
    assert m, f'missing passing RTL result N={n}'
    issues=re.search(r'adjacent_vector_MAC_issue_pairs=(\d+)',log)
    assert issues, f'missing issue coverage N={n}'
    row=dict(contexts=n, tiles=int(m[1]),words=int(m[2]),stalled_checks=int(m[3]),
             suite_cycles=int(m[4]),digest=m[5],adjacent_issue_pairs=int(issues[1]))
    rows.append(row)
assert len({(x['tiles'],x['words'],x['digest']) for x in rows})==1, 'A/B outputs differ'
assert rows[0]['adjacent_issue_pairs']==rows[1]['adjacent_issue_pairs']==0
assert rows[2]['adjacent_issue_pairs']>0, 'N4 did not exercise adjacent issue'
(out/'ab-result.json').write_text(json.dumps(dict(kind='isolated_RTL_not_board',rows=rows,
    note='Cycle totals include faults/reset/random stalls; not an end-to-end speedup.'),indent=2)+'\n')
print('PASS: original/N1/N4 independent-oracle word checks and matching digest; N4 adjacent issue exercised')

cycle_rows=[]
digests=[]
for n in (0,1,4):
    log=(out/f'cycles{n}.log').read_text()
    records=re.findall(r'CYCLE,dv=(\d+),fresh=(\d+),cycles=(\d+),words=(\d+)',log)
    assert len(records)==6, 'six controlled timing cases required'
    dg=re.search(r'CYCLE_DIGEST=([0-9a-f]+)',log)
    assert dg
    digests.append(dg[1])
    for dv,fresh,cycles,words in records:
        cycle_rows.append(dict(contexts=n,dv=int(dv),fresh=bool(int(fresh)),cycles=int(cycles),words=int(words)))
assert len(set(digests))==1, 'controlled-case actual outputs differ'
for r in cycle_rows:
    if r['contexts']==0:assert r['cycles']==17+88*r['dv'], r
    if r['contexts']==1:assert r['cycles']==17+89*r['dv'], r
(out/'controlled-cycles.json').write_text(json.dumps(dict(
    boundary='BEGIN handshake through last output handshake inclusive',
    conditions='always-valid weights/V, always-ready output, no reset/fault inside timed interval',
    scope='isolated PV only, not QK/softmax/HBM/normalize or end-to-end',
    actual_output_digest=digests[0],rows=cycle_rows),indent=2)+'\n')
import csv
with (out/'controlled-cycles.csv').open('w') as f:
    w=csv.DictWriter(f,fieldnames=list(cycle_rows[0]));w.writeheader();w.writerows(cycle_rows)
print('PASS: controlled identical-input no-stall RTL timing; actual output digests match')
