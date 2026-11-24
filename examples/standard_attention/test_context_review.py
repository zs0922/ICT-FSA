"""Synthetic corruption tests for saved-result review; not board evidence."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
import torch
from run_context_extension import review_case


class ContextReviewTests(unittest.TestCase):
    def test_corruptions_are_rejected(self):
        budget=dict(attention_calls=2,tiles=2,upload_bytes=32,download_bytes=16)
        acc=dict(attention_dispatches=2,submitted_tiles=2,completed_tiles=2,uploaded_bytes=32,downloaded_bytes=16)
        summary=dict(status='completed_measurement',prompt_token_ids=[[1]],native_ids=[0],teacher_forced_ids=[0],free_ids=[0],
                     same_context_logit_metrics=[{'max_abs':0.}],teacher_forced=acc,free=acc)
        call={'backend':dict(execution='xdma-sa01-unverified-image',submitted_tiles=1,completed_tiles=1,uploaded_bytes=16,downloaded_bytes=8)}
        original_calls={k:[copy.deepcopy(call),copy.deepcopy(call)] for k in ('teacher_forced','free')}
        logits={k:[torch.tensor([[1.,0.]])] for k in ('native','teacher_forced','free')}
        for corruption in ['none','missing_tokens','nonfinite_metric','nonfinite_logits','vocab_shape','wrong_ids','partial_call','wrong_count','software']:
            with self.subTest(corruption=corruption), tempfile.TemporaryDirectory() as tmp:
                out=Path(tmp);s=copy.deepcopy(summary);c=copy.deepcopy(original_calls);t=copy.deepcopy(logits)
                if corruption=='missing_tokens':s['free_ids']=[]
                if corruption=='nonfinite_metric':s['same_context_logit_metrics'][0]['max_abs']=float('nan')
                if corruption=='nonfinite_logits':t['free'][0][0,1]=float('nan')
                if corruption=='vocab_shape':t['teacher_forced'][0]=torch.tensor([[1.]])
                if corruption=='wrong_ids':s['native_ids']=s['teacher_forced_ids']=s['free_ids']=[1]
                if corruption=='partial_call':
                    c['free'][0]['backend']['completed_tiles']=0
                    c['free'][1]['backend']['completed_tiles']=2
                if corruption=='wrong_count':s['free']['uploaded_bytes']=0
                if corruption=='software':c['free'][0]['backend']['execution']='software-test'
                (out/'summary.json').write_text(json.dumps(s));(out/'calls.json').write_text(json.dumps(c))
                (out/'provenance.json').write_text(json.dumps(dict(model='test',prompt='test')))
                torch.save(t,out/'logits.pt')
                e=dict(out=tmp,model='test',prompt='test',input_tokens=1,output_tokens=1,prompt_token_ids=[1],per_trajectory_budget=budget)
                if corruption=='none':self.assertTrue(review_case(e)['tokens_match'])
                else:
                    with self.assertRaises(ValueError):review_case(e)

if __name__=='__main__':unittest.main()
