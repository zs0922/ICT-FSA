"""Synthetic benchmark corruption tests; no device or speedup evidence."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
import test_prefix_model as model_fixtures
from compare_prefix_benchmark import compare


class Tests(unittest.TestCase):
    def fixture(self,root):
        paths=model_fixtures.Tests().fixture(root)
        for index,path in enumerate(paths):
            p=json.loads((path/'provenance.json').read_text());p.update(benchmark_pairs=10,benchmark_warmups=3)
            (path/'provenance.json').write_text(json.dumps(p))
            summary=json.loads((path/'summary.json').read_text());calls=json.loads((path/'calls.json').read_text())
            rows=[]
            for phase,count in [('session_cold',1),('warmup',3),('measured',10)]:
                for i in range(count):
                    for backend in (('native','fpga') if i%2==0 else ('fpga','native')):
                        duration=1. if backend=='native' else (4. if index==0 else 2.)
                        acc=copy.deepcopy(summary['free']) if backend=='fpga' else {'attention_dispatches':0}
                        if backend=='fpga':acc['head_timing_seconds']={'prepare_seconds':.1}
                        rows.append(dict(status='completed',phase=phase,pair=i,backend=backend,result=dict(
                            token_ids=[0],accounting=acc,calls=calls['free'] if backend=='fpga' else [],
                            request=dict(request_seconds=duration,ttft_seconds=duration,inter_token_seconds=[],generated_tokens=1))))
            (path/'benchmark').mkdir()
            self.write(path,rows)
        return paths
    def write(self,path,rows):
        (path/'benchmark/samples.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
    def test_valid_and_corruptions(self):
        for kind in ('none','missing','nan_time','boundary','count','bytes','software','native_calls','token'):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                paths=self.fixture(Path(tmp));path=paths[1]
                rows=[json.loads(line) for line in (path/'benchmark/samples.jsonl').read_text().splitlines()]
                fpga=rows[1]['result']
                if kind=='missing':rows.pop()
                if kind=='nan_time':fpga['request']['request_seconds']=float('nan')
                if kind=='boundary':fpga['request']['ttft_seconds']=.5
                if kind=='count':fpga['request']['generated_tokens']=2
                if kind=='bytes':fpga['calls'][0]['backend']['uploaded_bytes']+=32
                if kind=='software':fpga['calls'][0]['backend']['execution']='software-protocol-emulation'
                if kind=='native_calls':rows[0]['result']['calls']=[{}]
                if kind=='token':fpga['token_ids']=[1]
                self.write(path,rows)
                if kind=='none':
                    r=compare(*paths);self.assertEqual(r['request_median_speedup'],2.)
                    self.assertEqual(r['native_request_median_ratio'],1.);self.assertIsNone(r['hardware_cycles'])
                else:
                    with self.assertRaises(ValueError):compare(*paths)

if __name__=='__main__':unittest.main()
