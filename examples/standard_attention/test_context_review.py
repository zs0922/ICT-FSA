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


class ComparisonGateTests(unittest.TestCase):
    def fixture(self):
        metric=dict(status='completed',free_tokens_match_native=True,measured_token_agreement=dict(matching_pairs=10,complete_pairs=10))
        return {'cases':[dict(model=m,case=n,input_tokens=l,output_tokens=g,baseline=copy.deepcopy(metric),candidate=copy.deepcopy(metric))
                         for m,short in [('qwen3',5),('deepseek-qwen',6)]
                         for n,l,g in [('short-out16',short,16),('in32-out8',32,8),('in128-out8',128,8)]]}
    def test_comparison_gate(self):
        from run_context_extension import check_comparison
        check_comparison(self.fixture())
        for mutation in ('duplicate','missing','wrong_length','incomplete','divergent','missing_pair'):
            with self.subTest(mutation=mutation):
                c=self.fixture()
                if mutation=='duplicate':c['cases'][5]=copy.deepcopy(c['cases'][0])
                if mutation=='missing':c['cases'].pop()
                if mutation=='wrong_length':c['cases'][0]['input_tokens']=6
                if mutation=='incomplete':c['cases'][0]['candidate']['status']='running'
                if mutation=='divergent':c['cases'][0]['candidate']['free_tokens_match_native']=False
                if mutation=='missing_pair':c['cases'][0]['candidate']['measured_token_agreement']['complete_pairs']=9
                with self.assertRaises(ValueError):check_comparison(c)

if __name__=='__main__':unittest.main()
