"""Opt-in P1 host observation. No device access at import/CLI; no poll policy change."""
import argparse
import json
import math
import time
from pathlib import Path
from mmio import STATUS, DONE, ERROR

PHASES = ('prepare_seconds', 'upload_seconds', 'control_submit_seconds',
          'control_wait_seconds', 'download_seconds')


class PollObserver:
    """Wrap an exclusively owned DescriptorPort, preserving its wait implementation.

    Only install between calls. No extra MMIO transactions; timing/counters add
    Python overhead. Native shadow submission remains delegated unchanged.
    """
    def __init__(self, port, clock=time.perf_counter):
        self.port, self.clock = port, clock
        self.totals = dict(wait_calls=0, poll_reads=0, incomplete_polls=0,
                           sleep_calls=0, requested_sleep_seconds=0.,
                           observed_sleep_seconds=0., failed_waits=0)

    def __getattr__(self, name):
        return getattr(self.port, name)

    def wait(self, **kwargs):
        p = self.port
        read, sleep = p._read, p.sleep
        completed_seen = False
        self.totals['wait_calls'] += 1
        def observed_read(offset):
            nonlocal completed_seen
            value = read(offset)
            if offset == STATUS and not completed_seen:
                self.totals['poll_reads'] += 1
                if value & (DONE | ERROR):
                    completed_seen = True
                else:
                    self.totals['incomplete_polls'] += 1
            return value
        def observed_sleep(seconds):
            self.totals['sleep_calls'] += 1
            self.totals['requested_sleep_seconds'] += seconds
            start = self.clock()
            try:
                return sleep(seconds)
            finally:
                self.totals['observed_sleep_seconds'] += self.clock() - start
        p._read, p.sleep = observed_read, observed_sleep
        try:
            return p.wait(**kwargs)
        except BaseException:
            self.totals['failed_waits'] += 1
            raise
        finally:
            p._read, p.sleep = read, sleep


def summarize_trace(trace):
    """Aggregate a single/grouped attention trace, retaining unallocated wall time."""
    heads = trace.get('head_traces', [trace])
    phases = {key: sum(h['timing'][key] for h in heads) for key in PHASES}
    head_total = sum(h['timing']['total_seconds'] for h in heads)
    total = trace.get('total_seconds', head_total)
    for value in (*phases.values(), head_total, total):
        if not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
            raise ValueError('nonfinite/negative host timing')
    if sum(phases.values()) > head_total + 1e-6 or head_total > total + 1e-6:
        raise ValueError('overlapping or inconsistent host timing boundaries')
    return dict(**phases, head_other_seconds=head_total-sum(phases.values()),
                group_other_seconds=total-head_total, backend_seconds=total)


def measure_request(callback, *, provenance, phase, request_id, observer=None,
                    metrics=None, clock=time.perf_counter):
    """Callback returns (output, backend_trace); caller journals outside timing.

    Entire callback is timed: include packing, casts, cache prep and CPU work in
    it. DeviceMetrics is existing MET1 client. Exception carries p1_record so
    callers can preserve partial evidence then re-raise without retry/recovery.
    """
    required = ('source_commit', 'bitstream_sha256', 'device', 'bdf', 'shape',
                'precision', 'causal', 'numerical_contract', 'clock_source')
    if any(key not in provenance for key in required):
        raise ValueError('missing identity/shape/numerical provenance')
    if phase not in ('session_cold', 'warmup', 'measured'):
        raise ValueError('explicit session_cold/warmup/measured phase required')
    instrumented_begin = clock()
    row = dict(schema='ict-fsa.p1-request', schema_version=1, request_id=request_id,
               phase=phase, provenance=dict(provenance), status='failed')
    before = dict(observer.totals) if observer else None
    measurement = None
    error = None
    entered = False
    try:
        measurement = metrics.measure() if metrics else None
        if measurement:
            measurement.__enter__()
            entered = True
        begin = clock()
        try:
            output, trace = callback()
        finally:
            row['request_seconds'] = clock()-begin
        row['backend_trace'] = trace
        row['host_phases'] = summarize_trace(trace)
        row['outside_backend_seconds'] = row['request_seconds']-row['host_phases']['backend_seconds']
        if row['outside_backend_seconds'] < -1e-6:
            raise ValueError('backend trace exceeds request window')
        row['status'] = 'completed_not_numerically_approved'
    except BaseException as exc:
        error = exc
        row['error'] = repr(exc)
    finally:
        if measurement and entered:
            try:
                measurement.__exit__(type(error) if error else None, error,
                                     error.__traceback__ if error else None)
            except BaseException as exc:
                if error is None:
                    error = exc
                    row.update(status='failed', error=repr(exc))
        if measurement:
            row['device_metrics'] = measurement.report
            row['metrics_capture_error'] = measurement.capture_error
        if observer:
            row['poll_observation'] = {k: observer.totals[k]-before[k] for k in before}
        row['measurement_note'] = ('instrumented_call_seconds includes observer bookkeeping, MET1 '
            'START/STOP/snapshot and the full callback; excludes caller journaling and preflight validation. '
            'request_seconds is the callback subset. Difference is measurement-wrapper cost, not pure '
            'MET1 cost; poll instrumentation overhead remains inside the callback. No numerical PASS implied.')
        row['instrumented_call_seconds'] = clock()-instrumented_begin
        row['outside_callback_seconds'] = (row['instrumented_call_seconds']-row['request_seconds']
                                            if 'request_seconds' in row else None)
    if error:
        error.p1_record = row
        raise error
    return output, row


def main():
    parser=argparse.ArgumentParser(description='Offline P1 JSONL summary; never opens a device')
    parser.add_argument('journal', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args=parser.parse_args()
    rows=[json.loads(line) for line in args.journal.read_text().splitlines() if line.strip()]
    # Preserve phase/identity per row; do not pool different models or cold/warm.
    summary=[]
    for row in rows:
        if row.get('schema') != 'ict-fsa.p1-request' or row.get('schema_version') != 1:
            raise ValueError('unsupported journal schema')
        item={key:row.get(key) for key in ('request_id','phase','provenance','status',
            'request_seconds','instrumented_call_seconds','outside_callback_seconds',
            'host_phases','outside_backend_seconds','poll_observation')}
        device=row.get('device_metrics')
        item['device_window_valid']=bool(device and device['status']['valid_complete_window'])
        item['device_derived']=device['derived'] if item['device_window_valid'] else None
        item['metrics_host_overhead']=device.get('host_timing_seconds') if device else None
        summary.append(item)
    with args.out.open('x') as stream:
        json.dump(dict(schema='ict-fsa.p1-summary', rows=summary,
                       note='No pooling, automatic speedup or numerical acceptance'),stream,indent=2,allow_nan=False)
        stream.write('\n')

if __name__ == '__main__':
    main()
