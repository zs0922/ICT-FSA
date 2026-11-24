import json
import tempfile
import unittest
from pathlib import Path
from run_candidate_after_baseline import check_baseline

class GateTests(unittest.TestCase):
    def fixture(self,p):
        (p/'baseline-matrix01.exit-code.txt').write_text('0\n')
        root=p/'baseline-matrix01';root.mkdir()
        (root/'completed.json').write_text(json.dumps({'cases':6}))
        entries=[]
        for i in range(6):
            out=root/str(i);(out/'benchmark').mkdir(parents=True)
            entries.append(dict(out=str(out),output_tokens=1,model='fixture',name=str(i)))
            (out/'summary.json').write_text(json.dumps(dict(status='completed_measurement',native_ids=[1],teacher_forced_ids=[1],free_ids=[1],same_context_logit_metrics=[{'max_abs':.001}])))
            b=dict(execution='xdma-sa01-unverified-image',submitted_tiles=1,completed_tiles=1)
            row=dict(status='completed',backend='fpga',result=dict(token_ids=[1],accounting=dict(attention_dispatches=28,submitted_tiles=28,completed_tiles=28),calls=[{'backend':b}]*28))
            (out/'benchmark/samples.jsonl').write_text((json.dumps(row)+'\n')*28)
        (root/'matrix.json').write_text(json.dumps({'entries':entries}))
    def test_success(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);self.fixture(p);self.assertEqual(len(check_baseline(p)),6)
    def test_failure_exit_stops(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'baseline-matrix01.exit-code.txt').write_text('1')
            with self.assertRaisesRegex(RuntimeError,'unsuccessfully'):check_baseline(p)
    def test_divergence_stops(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);self.fixture(p);s=p/'baseline-matrix01/5/summary.json'
            data=json.loads(s.read_text());data['free_ids']=[2];s.write_text(json.dumps(data))
            with self.assertRaisesRegex(RuntimeError,'divergence'):check_baseline(p)
if __name__=='__main__':unittest.main()
