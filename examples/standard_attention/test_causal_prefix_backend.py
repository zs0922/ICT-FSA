"""Opt-in scheduling candidate: software transport only, not FPGA acceptance."""
import unittest
import torch
from backend import AttentionBackend
from test_backend import EmulatedTransport

class PrefixBackendTests(unittest.TestCase):
    def test_full_and_prefix_schedules(self):
        torch.set_num_threads(2);torch.manual_seed(29)
        for dim in (16,64,128):
            for nq,nk,start in ((17,33,0),(33,64,3),(1,33,32),(7,19,32),(3,0,0)):
                for causal in (False,True):
                    with self.subTest(dim=dim,nq=nq,nk=nk,start=start,causal=causal):
                        q=torch.randint(-8,9,(nq,dim)).half()/8
                        k=torch.randint(-8,9,(nk,dim)).half()/8
                        v=torch.randint(-8,9,(nk,dim)).float()/8
                        outputs=[];traces=[]
                        for enabled in (False,True):
                            b=AttentionBackend(EmulatedTransport(),workspace_base=0,workspace_limit=24576,causal_prefix=enabled)
                            out,t=b.attention(q,k,v,query_start=start,causal=causal);outputs.append(out);traces.append(t)
                        torch.testing.assert_close(outputs[0],outputs[1],rtol=2e-5,atol=2e-6)
                        want=sum(max(1,((min(nk,start+qi+min(16,nq-qi)) if causal else nk)+15)//16) for qi in range(0,nq,16))
                        self.assertEqual(traces[1]['completed_tiles'],want)
                        self.assertEqual(traces[0]['downloaded_bytes'],traces[1]['downloaded_bytes'])
                        self.assertEqual(traces[1]['submitted_tiles'],want)

    def test_group_mutation_and_invalid_omitted_tail(self):
        torch.manual_seed(31)
        q=torch.randint(-8,9,(2,4,17,64)).half()/8
        k=torch.randint(-8,9,(2,2,49,64)).half()/8
        v=torch.randint(-8,9,(2,2,49,64)).float()/8
        t=EmulatedTransport();b=AttentionBackend(t,workspace_base=0,workspace_limit=24576,causal_prefix=True)
        for _ in range(2):
            a,trace=b.grouped_attention(q,k,v)
            full=AttentionBackend(EmulatedTransport(),workspace_base=0,workspace_limit=24576)
            expected,_=full.grouped_attention(q,k,v)
            torch.testing.assert_close(a,expected,rtol=2e-5,atol=2e-6)
            self.assertEqual(trace['completed_tiles'],24)
            k.neg_();v.add_(.125)
        before=t.uploads;k[0,0,-1,0]=float('nan')
        with self.assertRaises(ValueError):b.grouped_attention(q,k,v)
        self.assertEqual(t.uploads,before)
        # Single-head API must also validate future data omitted by the schedule.
        with self.assertRaises(ValueError):b.attention(q[0,0],k[0,0],v[0,0])
        self.assertEqual(t.uploads,before)


class PrefixRunnerTests(unittest.TestCase):
    def test_attention_count_gate_is_explicit(self):
        from run_board_attention import check_result,reference
        c=dict(q=torch.ones(17,16).half(),k=torch.ones(33,16).half(),v=torch.ones(33,16),query_start=0,causal=True)
        trace=dict(execution='xdma-sa01-unverified-image',submitted_tiles=3,completed_tiles=3)
        self.assertTrue(check_result(c,reference(c).float(),trace,causal_prefix=True)[1])
        with self.assertRaises(RuntimeError):check_result(c,reference(c).float(),trace)

    def test_qwen_adapter_cached_decode_with_prefix(self):
        from transformers import Qwen3Config,Qwen3ForCausalLM
        from transformers_adapter import TransformersAttentionAdapter
        from run_pretrained_fpga import trajectory
        torch.set_num_threads(2);torch.manual_seed(29)
        model=Qwen3ForCausalLM(Qwen3Config(vocab_size=64,hidden_size=512,intermediate_size=128,
            num_hidden_layers=2,num_attention_heads=4,num_key_value_heads=2,head_dim=128,
            _attn_implementation='eager')).eval()
        tokens=torch.arange(1,18)[None,:];ids,ref,_=trajectory(model,tokens,3)
        results=[]
        for enabled in (False,True):
            b=AttentionBackend(EmulatedTransport(),workspace_base=0,workspace_limit=24576,causal_prefix=enabled)
            adapter=TransformersAttentionAdapter(model,b,numeric_policy='fp16-qk-fp32-v-flush-subnormals')
            with adapter:actual,logits,_=trajectory(model,tokens,3,ids)
            self.assertEqual(actual,ids)
            self.assertEqual(sum(c['backend']['completed_tiles'] for c in adapter.records),56 if enabled else 64)
            results.append(logits)
        for full,prefix in zip(*results):torch.testing.assert_close(full,prefix,rtol=1e-5,atol=1e-5)

if __name__=='__main__':unittest.main()
