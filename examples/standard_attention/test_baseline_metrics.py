import json
from pathlib import Path
import tempfile
import unittest
from summarize_baseline_matrix import quantile,stats,summarize

class BaselineMetricsTests(unittest.TestCase):
    def test_quantile_small_samples(self):
        self.assertEqual(quantile([4,1,3,2],.5),2.5)
        self.assertAlmostEqual(quantile([1,2,3,4],.95),3.85)
        self.assertEqual(stats([])['n'],0)
        self.assertIsNone(stats([])['p99'])

    def row(self,backend):
        calls=[{'backend':dict(execution='xdma-sa01-unverified-image',submitted_tiles=1,completed_tiles=1)} for _ in range(112)]
        acc=dict(attention_dispatches=112,submitted_tiles=112,completed_tiles=112,uploaded_bytes=4096,downloaded_bytes=4096,head_timing_seconds={'prepare_seconds':1})
        return dict(status='completed',phase='measured',pair=0,backend=backend,result=dict(
            request=dict(request_seconds=5,ttft_seconds=2,inter_token_seconds=[1,1,1],generated_tokens=4),
            token_ids=[1,2,3,4],accounting=acc,calls=calls))

    def test_distinct_rates_and_pending(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'benchmark').mkdir()
            (p/'benchmark/samples.jsonl').write_text('\n'.join(json.dumps(self.row(b)) for b in ('native','fpga'))+'\n')
            s=summarize(dict(out=t,output_tokens=4))
            self.assertEqual(s['status'],'samples_pending')
            self.assertEqual(s['measured_token_agreement']['matching_pairs'],1)
            self.assertEqual(s['backends']['fpga']['generated_tokens_per_second'],.8)
            self.assertEqual(s['backends']['fpga']['decode_tokens_per_second'],1)
            self.assertIsNone(s['backends']['fpga']['hardware_cycles'])

    def test_incomplete_hardware_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'benchmark').mkdir();r=self.row('fpga')
            r['result']['calls'][0]['backend']['completed_tiles']=0
            (p/'benchmark/samples.jsonl').write_text(json.dumps(r)+'\n')
            with self.assertRaisesRegex(ValueError,'accounting mismatch'):summarize(dict(out=t,output_tokens=4))

    def test_llama_dispatch_count_from_pinned_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/"benchmark").mkdir()
            (p/"provenance.json").write_text(json.dumps(dict(model="llama-instruct",revision="9213176726f574b556790deb65791e0c5aa438b6")))
            row=self.row("fpga");row["result"]["calls"]=row["result"]["calls"][:64]
            row["result"]["accounting"].update(attention_dispatches=64,submitted_tiles=64,completed_tiles=64)
            (p/"benchmark/samples.jsonl").write_text(json.dumps(row)+"\n")
            self.assertEqual(summarize(dict(out=tmp,output_tokens=4))["sample_count"],1)
            (p/"provenance.json").write_text(json.dumps(dict(model="llama-instruct",revision="wrong")))
            with self.assertRaises(ValueError):summarize(dict(out=tmp,output_tokens=4))

    def test_failed_sample_is_not_throughput(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'benchmark').mkdir()
            (p/'benchmark/samples.jsonl').write_text(json.dumps(dict(status='failed',error='device timeout'))+'\n')
            self.assertEqual(summarize(dict(out=t))['status'],'failed_sample')
if __name__=='__main__':unittest.main()
