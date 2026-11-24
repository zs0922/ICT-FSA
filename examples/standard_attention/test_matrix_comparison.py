import json
from pathlib import Path
import tempfile
import unittest
from compare_baseline_matrix import check_provenance,read_protocol,MATCH_FIELDS
class Tests(unittest.TestCase):
    def provenance(self):
        p={k:'fixture' for k in MATCH_FIELDS};p['dry_run']=False;p['source_hashes']={'backend.py':'old','qk_layout.py':'old','run_pretrained_fpga.py':'fixed'};return p
    def test_only_allowed_code_diff(self):
        a=self.provenance();b=self.provenance();b['source_hashes']['backend.py']='new'
        self.assertEqual(check_provenance(a,b),['backend.py'])
        b['source_hashes']['run_pretrained_fpga.py']='new'
        with self.assertRaisesRegex(ValueError,'source changes'):check_provenance(a,b)
    def test_model_bit_thread_and_prompt_mismatch(self):
        for field in ('model_files','bitstream_sha256_operator_confirmed','threads','prompt'):
            a=self.provenance();b=self.provenance();b[field]='changed'
            with self.assertRaisesRegex(ValueError,field):check_provenance(a,b)
    def test_duplicate_rows_cannot_fake_completion(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/'benchmark').mkdir()
            r=dict(status='completed',phase='measured',pair=0,backend='native',result=dict(token_ids=[1],accounting={}))
            (p/'benchmark/samples.jsonl').write_text((json.dumps(r)+'\n')*28)
            with self.assertRaisesRegex(ValueError,'protocol'):read_protocol(p)
if __name__=='__main__':unittest.main()
