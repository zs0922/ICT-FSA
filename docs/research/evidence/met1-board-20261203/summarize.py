import json,statistics as s,csv
from pathlib import Path
base=Path(__file__).resolve().parent
rows=[]
for mode in ['python','native']:
 p=base/f'{mode}-requests.jsonl'
 if not p.exists():continue
 data=[json.loads(x) for x in p.read_text().splitlines()]
 assert len(data)==112
 assert all(x['numerical_pass'] and x['device_metrics']['status']['valid_complete_window'] for x in data)
 for name in dict.fromkeys(x['provenance']['case'] for x in data):
  a=[x for x in data if x['phase']=='measured' and x['provenance']['case']==name]
  avg=lambda f:s.mean(f(x) for x in a)
  raw=lambda x:x['device_metrics']['raw']
  r=dict(mode=mode,case=name,n=len(a),request_ms=avg(lambda x:x['request_seconds']*1000),std_ms=s.stdev(x['request_seconds']*1000 for x in a),busy_ms=avg(lambda x:raw(x)['core_busy_cycles']/150000),idle_pct=avg(lambda x:100*raw(x)['core_idle_cycles']/raw(x)['elapsed_cycles']),pv_lane_pct=avg(lambda x:100*raw(x)['pv_useful_mac_lanes']/raw(x)['pv_mac_slots']),pv_feedback_ms=avg(lambda x:raw(x)['pv_feedback_wait_cycles']/150000),pv_backpressure_ms=avg(lambda x:raw(x)['pv_output_backpressure_cycles']/150000),sleep_ms=avg(lambda x:x['poll_observation']['observed_sleep_seconds']*1000),tiles=a[0]['backend_trace']['submitted_tiles'],max_error=max(x['max_mixed_error'] for x in a))
  for k in ['prepare','upload','control_submit','control_wait','download','head_other']:
   r[k+'_ms']=avg(lambda x:x['host_phases'][k+'_seconds']*1000)
  rows.append(r)
with (base/'summary.csv').open('w') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
(base/'summary.json').write_text(json.dumps(rows,indent=2))
for r in rows:print(r['mode'],r['case'],'wall',round(r['request_ms'],3),'busy',round(r['busy_ms'],3),'idle%',round(r['idle_pct'],2),'lane%',round(r['pv_lane_pct'],2),'prepare/submit/wait/sleep',*[round(r[k+'_ms'],3) for k in ['prepare','control_submit','control_wait','sleep']])
