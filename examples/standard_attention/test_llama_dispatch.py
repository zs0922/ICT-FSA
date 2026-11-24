"""Llama architecture dispatch fixture: random weights, software transport, no board claim."""
import unittest
import torch
from transformers import LlamaConfig,LlamaForCausalLM
from backend import AttentionBackend
from test_backend import EmulatedTransport
from transformers_adapter import TransformersAttentionAdapter
from run_pretrained_fpga import trajectory,summarize_calls


class LlamaDispatchTests(unittest.TestCase):
    def test_d64_gqa_prefill_tail_and_cached_decode(self):
        torch.set_num_threads(2);torch.manual_seed(20261124)
        # Target head topology, reduced layer/MLP/vocabulary sizes. Not pretrained1B.
        model=LlamaForCausalLM(LlamaConfig(vocab_size=64,hidden_size=2048,
            intermediate_size=256,num_hidden_layers=2,num_attention_heads=32,
            num_key_value_heads=8,head_dim=64,max_position_embeddings=128,
            _attn_implementation='eager')).eval()
        tokens=torch.arange(1,18)[None,:]
        native,reference,_=trajectory(model,tokens,3)
        backend=AttentionBackend(EmulatedTransport(),workspace_base=0,workspace_limit=24576)
        adapter=TransformersAttentionAdapter(model,backend,numeric_policy='fp16-qk-fp32-v-flush-subnormals')
        with adapter:ids,actual,_=trajectory(model,tokens,3,native)
        self.assertEqual(len(adapter.records),6)
        self.assertEqual([r['query_length'] for r in adapter.records],[17,17,1,1,1,1])
        self.assertEqual([r['kv_length'] for r in adapter.records],[17,17,18,18,19,19])
        self.assertEqual(sum(r['backend']['completed_tiles'] for r in adapter.records),512)
        self.assertEqual(ids,native)
        for a,b in zip(actual,reference):torch.testing.assert_close(a,b,rtol=.01,atol=.02)
        self.assertEqual(model.config._attn_implementation,'eager')
        # Never accept this fixture as actual FPGA participation evidence.
        with self.assertRaises(RuntimeError):summarize_calls(adapter.records,6)

if __name__=='__main__':unittest.main()
