"""Repeated request protocol; callbacks own model timing, no device operations here."""
import json
from pathlib import Path


def run_pairs(native, fpga, out, *, warmups=3, repetitions=10):
    """Retain cold, warmup, measured and failed samples; never retry a callback.

    Callbacks must start a fresh model KV cache while retaining their loaded
    model and transport. Returned request timing excludes JSON serialization.
    First requests are session-cold (not OS-cache or power-on cold).
    """
    if warmups < 3 or repetitions < 10:
        raise ValueError('requires at least 3 warmups and 10 measured pairs')
    out=Path(out)
    out.mkdir(parents=True,exist_ok=False)
    schedule=[('session_cold',0),*[('warmup',i) for i in range(warmups)],
              *[('measured',i) for i in range(repetitions)]]
    completed=[]
    with (out/'samples.jsonl').open('x') as stream:
        for phase,index in schedule:
            order=('native','fpga') if index%2==0 else ('fpga','native')
            for name in order:
                row={'phase':phase,'pair':index,'backend':name,'order':list(order)}
                try:
                    row['result']=(native if name=='native' else fpga)()
                    row['status']='completed'
                except BaseException as exc:
                    row.update(status='failed',error=repr(exc))
                    stream.write(json.dumps(row)+'\n');stream.flush()
                    raise
                stream.write(json.dumps(row)+'\n');stream.flush()
                completed.append({k:row[k] for k in ('phase','pair','backend','status')})
    summary={'status':'completed_protocol','warmups_per_backend':warmups,
             'measured_pairs':repetitions,'samples':len(completed),
             'cold_scope':'first session request, not OS-cache/power-on cold',
             'fair_benchmark_accepted':False,
             'note':'Requires numerical review, idle-host evidence and matched provenance; no automatic speedup claim.'}
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    return summary
