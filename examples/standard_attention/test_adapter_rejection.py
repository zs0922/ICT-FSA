"""Model adapter rejection/poison contract; software only, no device access."""
import unittest
from types import SimpleNamespace
import torch
from transformers_adapter import TransformersAttentionAdapter


class Model(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.config=SimpleNamespace(model_type='qwen3',_attn_implementation='eager')
        self.q_proj=torch.nn.Linear(16,16);self.k_proj=torch.nn.Linear(16,16)
        self.layer_idx=0


class Backend:
    def __init__(self,fail=False):self.calls=0;self.fail=fail
    def grouped_attention(self,q,k,v,**kw):
        self.calls+=1
        if self.fail:raise IOError('injected DMA failure')
        return torch.zeros_like(q),{'execution':'software-test-only'}


class AdapterRejectionTests(unittest.TestCase):
    def inputs(self):
        q=torch.zeros(1,2,2,16);k=torch.zeros(1,1,3,16);v=k.clone()
        mask=torch.zeros(1,1,2,3);mask[0,0,0,2]=torch.finfo(torch.float32).min
        return q,k,v,mask

    def test_invalid_semantics_poison_without_backend_dispatch(self):
        for case in ['padding','future_visible','bias','nan_mask','no_mask','scale',
                     'sliding','dropout','weights','overflow','training','grad']:
            with self.subTest(case=case):
                model=Model().eval();backend=Backend()
                ad=TransformersAttentionAdapter(model,backend,numeric_policy='fp16-qk-fp32-v-flush-subnormals')
                q,k,v,mask=self.inputs();kw={'scaling':.25}
                if case=='padding':mask[0,0,1,0]=torch.finfo(mask.dtype).min
                if case=='future_visible':mask.zero_()
                if case=='bias':mask[0,0,1,0]=.1
                if case=='nan_mask':mask[0,0,1,0]=float('nan')
                if case=='no_mask':mask=None
                if case=='scale':kw['scaling']=1.
                if case=='sliding':kw['sliding_window']=2
                if case=='dropout':kw['dropout']=.1
                if case=='weights':kw['output_attentions']=True
                if case=='overflow':q[0,0,0,0]=1e10
                if case=='training':model.train()
                with ad:
                    with torch.set_grad_enabled(case=='grad'):
                        with self.assertRaises(ValueError):ad(model,q,k,v,mask,**kw)
                    self.assertTrue(ad.poisoned);self.assertEqual(backend.calls,0)
                    with torch.no_grad(),self.assertRaises(RuntimeError):
                        ad(model,*self.inputs(),scaling=.25)
                self.assertEqual(model.config._attn_implementation,'eager')

    def test_transport_failure_poison_and_registry_cleanup(self):
        from transformers.modeling_utils import ALL_ATTENTION_FUNCTIONS
        model=Model().eval();backend=Backend(fail=True)
        ad=TransformersAttentionAdapter(model,backend,numeric_policy='fp16-qk-fp32-v-flush-subnormals')
        with self.assertRaises(IOError):
            with ad,torch.no_grad():ad(model,*self.inputs(),scaling=.25)
        self.assertTrue(ad.poisoned);self.assertEqual(backend.calls,1)
        self.assertFalse(ad.active);self.assertNotIn(ad.name,ALL_ATTENTION_FUNCTIONS)
        self.assertEqual(model.config._attn_implementation,'eager')
        with ad,torch.no_grad(),self.assertRaises(RuntimeError):ad(model,*self.inputs(),scaling=.25)
        self.assertEqual(backend.calls,1)

if __name__=='__main__':unittest.main()
