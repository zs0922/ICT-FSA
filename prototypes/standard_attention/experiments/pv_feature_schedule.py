#!/usr/bin/env python3
"""Analytical issue schedule only. NOT an RTL or numerical simulator."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

RTL = Path(__file__).resolve().parents[1] / 'pv_accumulate.sv'

def source_contract():
    text = RTL.read_text()
    # Refuse stale assumptions when these control anchors change. This is not a parser/proof.
    anchors = ['phase<3', 'phase==3', 'phase==4', 'key_index==15',
               'value_ready=!reset && state==VALUES', 'state<=PREFETCH;emit_index<=0',
               'else begin emit_index<=emit_index+1\'b1;state<=PREFETCH;end',
               'perf_class=(phase==0 || phase==3 || phase==4) ? 3\'d1 : 3\'d3']
    missing = [x for x in anchors if x not in text]
    if missing:
        raise RuntimeError('RTL changed; manually re-audit schedule: ' + repr(missing))
    return hashlib.sha256(text.encode()).hexdigest()

def group_schedule(features):
    """All V feature vectors preloaded. One vector-FMA issue per clock.
    Result commits at launch+4; same feature next launch earliest launch+5.
    Fair rotating eligible feature, never reorders a feature's 17 operations.
    """
    remaining = [17] * features
    ready = [0] * features
    events = []
    t = cursor = feedback_gap = 0
    while any(remaining):
        eligible = [(cursor + k) % features for k in range(features)
                    if remaining[(cursor + k) % features] and ready[(cursor + k) % features] <= t]
        if eligible:
            f = eligible[0]
            events.append((t, f, 17 - remaining[f]))  # op 0=SCALE, 1..16=key 0..15
            remaining[f] -= 1
            ready[f] = t + 5
            cursor = (f + 1) % features
        else:
            feedback_gap += 1
        t += 1
    drain = 4  # final issue's capture/commit interval; not feedback-idle classification
    return dict(events=events, cycles=t + drain, feedback_issue_gap=feedback_gap,
                drain_cycles=drain)

def model(dv, n):
    if dv not in (16, 64, 128) or n not in (1, 2, 4, 8):
        raise ValueError('supported dv=16/64/128 and N=1/2/4/8')
    groups = [group_schedule(min(n, dv - base)) for base in range(0, dv, n)]
    compute = sum(g['cycles'] for g in groups)
    # Begin handshake 1 + weight handshakes 16. Always-ready V/out, no fetch latency.
    total = 17 + dv + compute + 2 * dv
    return dict(dv=dv, contexts=n, model='unimplemented_group_preload_ideal_ports',
                legacy_cycles=17 + 88 * dv, candidate_cycles=total,
                vector_fma_issues=17 * dv, pv_mac_issue_cycles=16 * dv,
                feedback_issue_gap=sum(g['feedback_issue_gap'] for g in groups),
                pipeline_drain_cycles=sum(g['drain_cycles'] for g in groups),
                v_handshake_cycles=dv, output_prefetch_emit_cycles=2 * dv,
                compute_cycles=compute,
                legacy_MET1_feedback_class_cycles=34 * dv,
                per_context_payload_bytes=128, extra_context_payload_bytes=(n-1)*128,
                shared_history_work_bytes=16384,
                ideal_schedule_ratio=(17 + 88*dv)/total)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    sha = source_contract()
    a.out.mkdir(parents=True, exist_ok=False)
    rows = [model(d, n) for d in (16,64,128) for n in (1,2,4,8)]
    with (a.out/'schedule.csv').open('w') as f:
        w=csv.DictWriter(f, fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    (a.out/'manifest.json').write_text(json.dumps(dict(
        kind='analytical_not_RTL_not_board', rtl_sha256=sha,
        model_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        assumptions=['always-ready inputs/output', 'one FMA issue/clock across features',
                     'dependency distance 5', 'group preload serialized before compute',
                     'ideal state/V/tag ports; implementation required',
                     'no QK/softmax/HBM/normalize/model time included'], rows=rows), indent=2)+'\n')
    print(a.out/'schedule.csv')

if __name__ == '__main__': main()
