import json
import tempfile
import unittest
from pathlib import Path
from benchmark_requests import run_pairs

class ProtocolTests(unittest.TestCase):
    def test_order_counts_and_raw_samples(self):
        events=[]
        def call(name):
            events.append(name)
            return {'tokens':[1], 'request_seconds':1}
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/'new'
            summary=run_pairs(lambda:call('native'),lambda:call('fpga'),out)
            rows=[json.loads(x) for x in (out/'samples.jsonl').read_text().splitlines()]
            self.assertEqual(len(rows),28)
            self.assertEqual(sum(r['phase']=='measured' for r in rows),20)
            measured=[r['backend'] for r in rows if r['phase']=='measured']
            self.assertEqual(measured[:8],['native','fpga','fpga','native']*2)
            self.assertEqual(events,[r['backend'] for r in rows])
            self.assertFalse(summary['fair_benchmark_accepted'])
            with self.assertRaises(FileExistsError):run_pairs(lambda:None,lambda:None,out)
    def test_failure_saved_and_not_retried(self):
        calls=[]
        def bad():
            calls.append(1)
            raise RuntimeError('device fault')
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/'new'
            with self.assertRaisesRegex(RuntimeError,'device fault'):
                run_pairs(lambda:{'ok':True},bad,out)
            rows=[json.loads(x) for x in (out/'samples.jsonl').read_text().splitlines()]
            self.assertEqual(len(calls),1)
            self.assertEqual([r['status'] for r in rows],['completed','failed'])
            self.assertFalse((out/'summary.json').exists())
    def test_invalid_counts_do_not_run_or_create(self):
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)/'new'
            with self.assertRaises(ValueError):run_pairs(None,None,out,repetitions=9)
            self.assertFalse(out.exists())

if __name__=='__main__':unittest.main()
