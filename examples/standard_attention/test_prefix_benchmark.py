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
    def test_llama_d64_full_prefix_accounting(self):
        from compare_prefix_model import prefix_budget
        from plan_context_extension import budget
        with tempfile.TemporaryDirectory() as tmp:
            paths=self.fixture(Path(tmp))
            for index,path in enumerate(paths):
                p=json.loads((path/"provenance.json").read_text());p.update(model="llama-instruct",revision="9213176726f574b556790deb65791e0c5aa438b6")
                (path/"provenance.json").write_text(json.dumps(p))
                b=(prefix_budget if index else budget)(17,1,32,layers=16,head_dim=64)
                calls=[{"backend":dict(execution="xdma-sa01-unverified-image",submitted_tiles=b["tiles"]//16,completed_tiles=b["tiles"]//16,uploaded_bytes=b["upload_bytes"]//16,downloaded_bytes=b["download_bytes"]//16)} for _ in range(16)]
                acc=dict(attention_dispatches=16,submitted_tiles=b["tiles"],completed_tiles=b["tiles"],uploaded_bytes=b["upload_bytes"],downloaded_bytes=b["download_bytes"],head_timing_seconds={"prepare_seconds":.1})
                summary=json.loads((path/"summary.json").read_text());summary.update(teacher_forced=acc,free=acc)
                (path/"summary.json").write_text(json.dumps(summary))
                (path/"calls.json").write_text(json.dumps(dict(teacher_forced=calls,free=calls)))
                rows=[json.loads(line) for line in (path/"benchmark/samples.jsonl").read_text().splitlines()]
                for row in rows:
                    if row["backend"]=="fpga":row["result"].update(accounting=acc,calls=calls)
                self.write(path,rows)
            self.assertEqual(compare(*paths)["status"],"paired_prefix_benchmark_checked")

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
