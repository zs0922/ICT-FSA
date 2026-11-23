"""Parse Vivado global setup/hold/pulse-width summary; NOT full sign-off."""
import argparse
import gzip
import json
import math
from pathlib import Path
import re

FIELDS=('wns_ns','tns_ns','setup_failing','setup_total','whs_ns','ths_ns',
        'hold_failing','hold_total','wpws_ns','tpws_ns','pulse_failing','pulse_total')

def inspect(text):
    match=re.search(r'WNS\(ns\)[^\n]*\n\s*-+[^\n]*\n\s*([^\n]+)',text)
    if not match:raise ValueError('missing global summary with pulse-width checks')
    words=match[1].split()
    if len(words)!=12:raise ValueError('unexpected summary column count')
    values={}
    for i,(field,word) in enumerate(zip(FIELDS,words)):
        if i%4 in (2,3):
            if not re.fullmatch(r'\d+',word):raise ValueError('invalid endpoint count')
            values[field]=int(word)
        else:
            value=float(word)
            if not math.isfinite(value):raise ValueError('nonfinite timing slack')
            values[field]=value
    failures=[]
    for offset in (0,4,8):
        slack,total_slack,failing,total=[values[f] for f in FIELDS[offset:offset+4]]
        if slack<0 or total_slack!=0 or failing!=0:failures.append(FIELDS[offset].split('_')[0])
        if total<=0:failures.append(FIELDS[offset]+'_no_endpoints')
        if failing>total:raise ValueError('failing count exceeds total')
    return {'metrics':values,'timing_summary_pass':not failures,'failures':failures,
            'full_physical_acceptance':False,
            'remaining_review':['route completion','DRC','clock periods','unconstrained endpoints','exceptions','CDC/reset']}

def main():
    p=argparse.ArgumentParser();p.add_argument('report',type=Path);a=p.parse_args()
    text=gzip.open(a.report,'rt').read() if a.report.suffix=='.gz' else a.report.read_text()
    result=inspect(text);print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['timing_summary_pass'] else 1)
if __name__=='__main__':main()
