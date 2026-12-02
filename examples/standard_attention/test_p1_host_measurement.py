import unittest
import tempfile
import subprocess
import sys
import json
from pathlib import Path
from test_mmio import Transport, fixture
from p1_host_measurement import PollObserver, summarize_trace, measure_request

class Tests(unittest.TestCase):
    def test_done_has_one_poll_and_no_sleep(self):
        t=Transport(); p=t.client(); p.submit(fixture()); t.complete()
        observer=PollObserver(p,clock=t.clock)
        observer.wait(timeout_seconds=1)
        self.assertEqual(observer.totals['poll_reads'],1)
        self.assertEqual(observer.totals['sleep_calls'],0)
        self.assertFalse(p.poisoned)

    def test_delayed_done_counts_sleep_and_restores(self):
        t=Transport(); p=t.client(); p.submit(fixture())
        def sleep(seconds):
            t.sleep(seconds);t.complete()
        p.sleep=sleep
        observer=PollObserver(p,clock=t.clock)
        observer.wait(timeout_seconds=1)
        self.assertIs(p.sleep,sleep)
        self.assertEqual(observer.totals['poll_reads'],2)
        self.assertEqual(observer.totals['incomplete_polls'],1)
        self.assertAlmostEqual(observer.totals['observed_sleep_seconds'],.0001)

    def test_timeout_keeps_original_poison(self):
        t=Transport();p=t.client();p.submit(fixture());original=p._read
        observer=PollObserver(p,clock=t.clock)
        with self.assertRaises(TimeoutError):observer.wait(timeout_seconds=.0002)
        self.assertEqual(p._read,original)
        self.assertTrue(p.poisoned)
        self.assertIsNotNone(p.inflight)
        self.assertEqual(observer.totals['failed_waits'],1)

    def test_offline_cli_preserves_phases_and_refuses_overwrite(self):
        script=Path(__file__).with_name('p1_host_measurement.py')
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'samples.jsonl'; target=Path(tmp)/'summary.json'
            rows=[dict(schema='ict-fsa.p1-request',schema_version=1,request_id=str(i),
                       phase=phase,status='failed',provenance={})
                  for i,phase in enumerate(('session_cold','warmup','measured'))]
            source.write_text(''.join(json.dumps(row)+'\n' for row in rows))
            command=[sys.executable,str(script),str(source),'--out',str(target)]
            subprocess.run(command,check=True,capture_output=True)
            parsed=json.loads(target.read_text())
            self.assertEqual([r['phase'] for r in parsed['rows']],
                             ['session_cold','warmup','measured'])
            self.assertTrue(all(r['device_derived'] is None for r in parsed['rows']))
            self.assertNotEqual(subprocess.run(command,capture_output=True).returncode,0)

    def test_host_conservation(self):
        trace={'timing':dict(prepare_seconds=1,upload_seconds=2,control_submit_seconds=3,
                           control_wait_seconds=4,download_seconds=5,total_seconds=16)}
        self.assertEqual(summarize_trace(trace)['head_other_seconds'],1)
        group=dict(head_traces=[trace,trace],total_seconds=33)
        self.assertEqual(summarize_trace(group)['group_other_seconds'],1)
        trace['timing']['total_seconds']=1
        with self.assertRaises(ValueError):summarize_trace(trace)

    def test_metric_start_failure_does_not_stop_unowned_window(self):
        class Window:
            report=None
            capture_error=None
            def __enter__(self):raise RuntimeError('busy')
            def __exit__(self,*args):raise AssertionError('must not stop')
        class Metrics:
            def measure(self):return Window()
        provenance={k:'test' for k in ('source_commit','bitstream_sha256','device','bdf',
                    'shape','precision','causal','numerical_contract','clock_source')}
        with self.assertRaises(RuntimeError) as c:
            measure_request(lambda:None,provenance=provenance,phase='measured',
                            request_id='x',metrics=Metrics())
        self.assertEqual(str(c.exception),'busy')
        self.assertNotIn('request_seconds',c.exception.p1_record)

    def test_success_measures_full_callback(self):
        provenance={k:'test' for k in ('source_commit','bitstream_sha256','device','bdf',
                    'shape','precision','causal','numerical_contract','clock_source')}
        trace={'timing':dict(prepare_seconds=1,upload_seconds=2,control_submit_seconds=3,
                           control_wait_seconds=4,download_seconds=5,total_seconds=16)}
        ticks=iter([0.,1.,21.,23.])
        output,row=measure_request(lambda:('output',trace),provenance=provenance,
              phase='warmup',request_id='x',clock=lambda:next(ticks))
        self.assertEqual(output,'output')
        self.assertEqual(row['outside_backend_seconds'],4.)
        self.assertEqual(row['request_seconds'],20.)
        self.assertEqual(row['instrumented_call_seconds'],23.)
        self.assertEqual(row['outside_callback_seconds'],3.)
        self.assertEqual(row['status'],'completed_not_numerically_approved')

    def test_instrumented_window_includes_metrics_and_failure_costs(self):
        provenance={k:'test' for k in ('source_commit','bitstream_sha256','device','bdf',
                    'shape','precision','causal','numerical_contract','clock_source')}
        trace={'timing':dict(prepare_seconds=1,upload_seconds=2,control_submit_seconds=3,
                           control_wait_seconds=4,download_seconds=5,total_seconds=16)}
        for mode in ('ok','callback_failure','stop_failure','start_failure'):
            now=[0.]
            class Window:
                report=None
                capture_error=None
                exits=0
                def __enter__(self):
                    now[0]+=2
                    if mode=='start_failure':raise RuntimeError('start')
                def __exit__(self,*args):
                    self.exits+=1
                    now[0]+=5
                    if mode=='stop_failure':raise RuntimeError('stop')
                    self.report={}
            window=Window()
            class Metrics:
                def measure(self):return window
            def callback():
                now[0]+=20
                if mode=='callback_failure':raise RuntimeError('callback')
                return 'result',trace
            if mode=='ok':
                _,row=measure_request(callback,provenance=provenance,phase='measured',
                            request_id=mode,metrics=Metrics(),clock=lambda:now[0])
            else:
                with self.assertRaises(RuntimeError) as c:
                    measure_request(callback,provenance=provenance,phase='measured',
                            request_id=mode,metrics=Metrics(),clock=lambda:now[0])
                row=c.exception.p1_record
                self.assertEqual(row['status'],'failed')
            if mode=='start_failure':
                self.assertEqual(row['instrumented_call_seconds'],2.)
                self.assertIsNone(row['outside_callback_seconds'])
                self.assertEqual(window.exits,0)
            else:
                self.assertEqual(row['request_seconds'],20.)
                self.assertEqual(row['instrumented_call_seconds'],27.)
                self.assertEqual(row['outside_callback_seconds'],7.)
                self.assertEqual(window.exits,1)

    def test_exception_record_without_recovery(self):
        provenance={k:'test' for k in ('source_commit','bitstream_sha256','device','bdf',
                    'shape','precision','causal','numerical_contract','clock_source')}
        def bad():raise OSError('original')
        with self.assertRaises(OSError) as c:
            measure_request(bad,provenance=provenance,phase='measured',request_id='x')
        self.assertEqual(c.exception.p1_record['status'],'failed')
        self.assertIn('request_seconds',c.exception.p1_record)

if __name__=='__main__':unittest.main()
