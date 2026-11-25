"""Real GenerationMixin with reduced random/zero models; software transport only."""
import unittest
import torch
from transformers import LlamaConfig,LlamaForCausalLM
from backend import AttentionBackend
from test_backend import EmulatedTransport
from transformers_adapter import TransformersAttentionAdapter
from standard_generate import generate

class Tests(unittest.TestCase):
    def model(self,eos):
        torch.set_num_threads(2);torch.manual_seed(42)
        m=LlamaForCausalLM(LlamaConfig(vocab_size=16,hidden_size=128,intermediate_size=64,
            num_hidden_layers=2,num_attention_heads=2,num_key_value_heads=1,head_dim=64,
            bos_token_id=1,eos_token_id=eos,pad_token_id=0,_attn_implementation='eager')).eval()
        for p in m.parameters():p.data.zero_()
        return m
    def test_eos_and_limit_dispatch_counts(self):
        for eos,expected,reason in (([0,3],1,'eos'),[3,4,'max_new_tokens']):
            with self.subTest(eos=eos):
                m=self.model(eos);tokens=torch.tensor([[1,3,0,2]])
                native=generate(m,tokens,max_new_tokens=4)
                backend=AttentionBackend(EmulatedTransport(),workspace_base=0,workspace_limit=24576)
                adapter=TransformersAttentionAdapter(m,backend,numeric_policy='fp16-qk-fp32-v-flush-subnormals')
                with adapter:actual=generate(m,tokens,max_new_tokens=4)
                self.assertEqual(actual['token_ids'],native['token_ids'])
                self.assertEqual(actual['token_ids'],[0]*expected)
                self.assertEqual(actual['stop_reason'],reason)
                self.assertEqual(len(adapter.records),2*expected)
                self.assertEqual([r['query_length'] for r in adapter.records],[4,4]+[1]*(2*(expected-1)))
                self.assertEqual(m.config._attn_implementation,'eager')
    def test_invalid_inputs_precede_model_call(self):
        m=self.model(0)
        for tokens,limit in ((torch.empty((1,0),dtype=torch.long),4),(torch.tensor([[16]]),4),(torch.tensor([[1]]),True),(torch.tensor([[1.]]),4)):
            with self.assertRaises(ValueError):generate(m,tokens,max_new_tokens=limit)
        m.generation_config.eos_token_id=None
        with self.assertRaises(ValueError):generate(m,torch.tensor([[1]]),max_new_tokens=4)

if __name__=='__main__':unittest.main()
