"""Synthetic saved-model evidence checks, not pretrained or FPGA evidence."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
import torch
from compare_prefix_model import compare, prefix_budget
from compare_baseline_matrix import MATCH_FIELDS
from plan_context_extension import REVISIONS, budget


class Tests(unittest.TestCase):
    def test_budget(self):
        for n,want in ((256,83776),(512,280896),(1024,1019200)):
            b=prefix_budget(n,4,16)
            self.assertEqual(b['tiles'],want)
            self.assertEqual(b['download_bytes'],budget(n,4,16)['download_bytes'])
        self.assertEqual(prefix_budget(17,1,16)['tiles'],28*16*3)
        for bad in (0,-1,True,1.5):
            with self.assertRaises(ValueError):prefix_budget(bad,4,16)
    def test_llama_budget(self):
        b=budget(6,4,32,layers=16,head_dim=64)
        self.assertEqual((b["attention_calls"],b["tiles"],b["upload_bytes"],b["download_bytes"]),(64,2048,16777216,8388608))
        self.assertEqual(prefix_budget(17,1,32,layers=16,head_dim=64)["tiles"],1536)
        self.assertEqual(budget(17,1,32,layers=16,head_dim=64)["tiles"],2048)
        for kw in ({"layers":0},{"head_dim":32},{"head_dim":True}):
            with self.assertRaises(ValueError):budget(6,4,32,**kw)

    def fixture(self,root):
        paths=[root/x for x in ('full','prefix')]
        for path,mode in zip(paths,(False,True)):
            path.mkdir()
            p={f:'fixture' for f in MATCH_FIELDS}
            p.update(model='qwen3',revision=REVISIONS['qwen3'][0],dry_run=False,
                     causal_prefix=mode,source_hashes={'fixture':'same'})
            b=prefix_budget(17,1,16) if mode else budget(17,1,16)
            calls={kind:[{'backend':dict(execution='xdma-sa01-unverified-image',
                     submitted_tiles=b['tiles']//28,completed_tiles=b['tiles']//28,
                     uploaded_bytes=b['upload_bytes']//28,downloaded_bytes=b['download_bytes']//28)}
                     for _ in range(28)] for kind in ('teacher_forced','free')}
            acc=dict(attention_dispatches=28,submitted_tiles=b['tiles'],completed_tiles=b['tiles'],
                     uploaded_bytes=b['upload_bytes'],downloaded_bytes=b['download_bytes'])
            s=dict(status='completed_measurement',prompt_token_ids=[list(range(17))],native_ids=[0],
                   teacher_forced_ids=[0],free_ids=[0],same_context_logit_metrics=[{'max_abs':0.}],
                   teacher_forced=copy.deepcopy(acc),free=copy.deepcopy(acc))
            for name,obj in [('summary',s),('provenance',p),('calls',calls)]:
                (path/(name+'.json')).write_text(json.dumps(obj))
            torch.save({k:[torch.tensor([[1.,0.]])] for k in ('native','teacher_forced','free')},path/'logits.pt')
        return paths
    def test_valid_and_corrupt(self):
        for corruption in ('none','mode','revision','source','tokens','count','logits'):
            with self.subTest(corruption=corruption),tempfile.TemporaryDirectory() as d:
                paths=self.fixture(Path(d));path=paths[1]
                if corruption in ('mode','revision','source'):
                    p=json.loads((path/'provenance.json').read_text())
                    p[{'mode':'causal_prefix','revision':'revision','source':'source_hashes'}[corruption]]=False
                    (path/'provenance.json').write_text(json.dumps(p))
                if corruption in ('tokens','count'):
                    s=json.loads((path/'summary.json').read_text())
                    if corruption=='tokens':s['prompt_token_ids'][0][0]=99
                    else:s['free']['submitted_tiles']+=1
                    (path/'summary.json').write_text(json.dumps(s))
                if corruption=='logits':
                    t=torch.load(path/'logits.pt',weights_only=True);t['free'][0][0,1]=0.001
                    torch.save(t,path/'logits.pt')
                if corruption=='none':self.assertEqual(compare(*paths)['status'],'paired_model_trajectory_pass')
                else:
                    with self.assertRaises(ValueError):compare(*paths)

if __name__=='__main__':unittest.main()
