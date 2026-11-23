"""Runner accounting/preflight tests: no device access or board claims."""
import tempfile
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import torch
from run_pretrained_fpga import summarize_calls,trajectory,validate_inputs

class RunnerTests(unittest.TestCase):
    def test_accounting_rejects_emulation_and_missing_calls(self):
        with self.assertRaises(RuntimeError):summarize_calls([],1)
        with self.assertRaises(RuntimeError):summarize_calls([{'backend':{'execution':'software-protocol-emulation'}}],1)
    def test_accounting_requires_completions(self):
        b={'execution':'xdma-sa01-unverified-image','submitted_tiles':2,'completed_tiles':1}
        with self.assertRaises(RuntimeError):summarize_calls([{'backend':b}],1)
    def test_accounting_times_are_not_hardware_time(self):
        keys=('prepare_seconds','upload_seconds','control_submit_seconds','control_wait_seconds','download_seconds','total_seconds')
        b={'execution':'xdma-sa01-unverified-image','submitted_tiles':2,'completed_tiles':2,
           'uploaded_bytes':64,'downloaded_bytes':32,'head_traces':[{'timing':dict.fromkeys(keys,0.1)}]}
        s=summarize_calls([{'backend':b}],1)
        self.assertEqual(s['completed_tiles'],2);self.assertIsNone(s['hardware_execution_seconds'])
    def test_snapshot_config_and_tokenizer_are_pinned(self):
        import run_pretrained_fpga as runner
        lock=json.loads(Path(runner.__file__).with_name('qwen3_snapshot.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            snapshot=Path(tmp)/lock['revision'];snapshot.mkdir()
            for name in lock['files']:(snapshot/name).touch()
            config={'model_type':'qwen3','num_hidden_layers':28,'num_attention_heads':16,
                    'num_key_value_heads':8,'head_dim':128}
            (snapshot/'config.json').write_text(json.dumps(config))
            bit=Path(tmp)/'candidate.bit';bit.touch()
            def digest(p):return '0'*64 if p==bit else lock['files'][p.name]
            with patch.object(runner,'sha256',side_effect=digest):
                self.assertEqual(validate_inputs(snapshot,bit,'0'*64,True),lock['files'])
            def corrupt_tokenizer(p):return 'f'*64 if p.name=='tokenizer.json' else digest(p)
            with patch.object(runner,'sha256',side_effect=corrupt_tokenizer):
                with self.assertRaisesRegex(ValueError,'tokenizer'):
                    validate_inputs(snapshot,bit,'0'*64,True)
            def corrupt_config(p):return 'f'*64 if p.name=='config.json' else digest(p)
            with patch.object(runner,'sha256',side_effect=corrupt_config):
                with self.assertRaisesRegex(ValueError,'config'):
                    validate_inputs(snapshot,bit,'0'*64,True)
    def test_deepseek_requires_its_own_lock(self):
        import run_pretrained_fpga as runner
        lock=json.loads(Path(runner.__file__).with_name('deepseek_snapshot.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            snapshot=Path(tmp)/lock['revision'];snapshot.mkdir()
            for name in lock['files']:(snapshot/name).touch()
            (snapshot/'config.json').write_text(json.dumps(runner.MODELS['deepseek-qwen'][1]))
            bit=Path(tmp)/'not-a-real-image.fixture';bit.touch()
            def digest(p):return '0'*64 if p==bit else lock['files'][p.name]
            with patch.object(runner,'sha256',side_effect=digest):
                self.assertEqual(validate_inputs(snapshot,bit,'0'*64,True,'deepseek-qwen'),lock['files'])
                with self.assertRaisesRegex(ValueError,'snapshot'):
                    validate_inputs(snapshot,bit,'0'*64,True,'qwen3')
                with self.assertRaisesRegex(ValueError,'loaded image'):
                    validate_inputs(snapshot,bit,'f'*64,True,'deepseek-qwen')
    def test_ownership_rejected_before_file_io(self):
        with self.assertRaises(ValueError):validate_inputs(Path('/nonexistent'),Path('/nonexistent'),'0'*64,False)
    def test_failed_run_preserves_records_and_closes_without_fallback(self):
        for benchmark_pairs in (0,10):
            with self.subTest(benchmark_pairs=benchmark_pairs):
                import run_pretrained_fpga as runner
                from transformers import Qwen3Config,Qwen3ForCausalLM
                from test_backend import EmulatedTransport
                model=Qwen3ForCausalLM(Qwen3Config(vocab_size=64,hidden_size=32,intermediate_size=64,
                    num_hidden_layers=1,num_attention_heads=2,num_key_value_heads=1,head_dim=16,
                    _attn_implementation='eager')).eval()
                transport=EmulatedTransport();transport.close=lambda:setattr(transport,'closed',True)
                with tempfile.TemporaryDirectory() as tmp:
                    out=Path(tmp)/'result';mmio=Path(tmp)/'mmio.py';mmio.touch()
                    args=['runner','--snapshot',tmp,'--out',str(out),'--bitstream',tmp,
                          '--confirm-loaded-bit-sha256','0'*64,'--exclusive-device-and-workspace',
                          '--device','xdma0','--bdf','0000:18:00.0','--mmio-module',str(mmio),
                          '--workspace-base','0','--new-tokens','1',
                          '--benchmark-pairs',str(benchmark_pairs)]
                    with patch.object(sys,'argv',args), patch.object(runner,'validate_inputs',return_value={}), \
                         patch.object(runner.AutoModelForCausalLM,'from_pretrained',return_value=model), \
                         patch.object(runner,'XDMATransport',return_value=transport):
                        # A callable tokenizer fixture; no model/network/device download.
                        class Tokenizer:
                            def __call__(self,*a,**k):return {'input_ids':torch.tensor([[1,2]])}
                            def decode(self,ids):return str(ids)
                        with patch.object(runner.AutoTokenizer,'from_pretrained',return_value=Tokenizer()):
                            with self.assertRaisesRegex(RuntimeError,'non-XDMA'):
                                runner.main()
                    self.assertTrue(transport.closed)
                    summary=json.loads((out/'summary.json').read_text())
                    self.assertEqual(summary['status'],'failed');self.assertFalse(summary['workspace_reusable'])
                    if benchmark_pairs:
                        partial=json.loads((out/'benchmark-failed-calls.json').read_text())
                        self.assertEqual(len(partial),1)
                        samples=[json.loads(x) for x in (out/'benchmark/samples.jsonl').read_text().splitlines()]
                        self.assertEqual([x['status'] for x in samples],['completed','failed'])
                        self.assertEqual([x['backend'] for x in samples],['native','fpga'])
                        self.assertFalse((out/'benchmark/summary.json').exists())
                        self.assertEqual(json.loads((out/'calls.json').read_text()),{})
                    else:
                        self.assertEqual(len(json.loads((out/'calls.json').read_text())['teacher_forced']),1)

    def test_benchmark_reuses_session_and_starts_fresh_model_cache(self):
        # Synthetic transport identity only for runner control-flow coverage.
        # This fixture never accesses XDMA and is not board acceptance evidence.
        import contextlib,io
        import run_pretrained_fpga as runner
        from transformers import Qwen3Config,Qwen3ForCausalLM
        from test_backend import EmulatedTransport
        torch.set_num_threads(2);torch.manual_seed(42)
        model=Qwen3ForCausalLM(Qwen3Config(vocab_size=64,hidden_size=32,intermediate_size=64,
            num_hidden_layers=1,num_attention_heads=2,num_key_value_heads=1,head_dim=16,
            _attn_implementation='eager')).eval()
        transport=EmulatedTransport()
        transport.execution_backend='xdma-sa01-unverified-image'
        transport.close=lambda:setattr(transport,'closed',True)
        cache_entries=[]
        original=model.forward
        def observed(*args,**kwargs):
            cache_entries.append(kwargs.get('past_key_values') is None)
            return original(*args,**kwargs)
        class Tokenizer:
            def __call__(self,*a,**k):return {'input_ids':torch.tensor([[1,2]])}
            def decode(self,ids):return str(ids)
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'result';mmio=Path(tmp)/'mmio.py';mmio.touch()
            args=['runner','--snapshot',tmp,'--out',str(out),'--bitstream',tmp,
                  '--confirm-loaded-bit-sha256','0'*64,'--exclusive-device-and-workspace',
                  '--device','xdma0','--bdf','0000:18:00.0','--mmio-module',str(mmio),
                  '--workspace-base','0','--new-tokens','2','--benchmark-pairs','10']
            with patch.object(sys,'argv',args), patch.object(runner,'validate_inputs',return_value={}), \
                 patch.object(runner.AutoModelForCausalLM,'from_pretrained',return_value=model), \
                 patch.object(runner.AutoTokenizer,'from_pretrained',return_value=Tokenizer()), \
                 patch.object(runner,'XDMATransport',return_value=transport) as opened, \
                 patch.object(model,'forward',side_effect=observed), contextlib.redirect_stdout(io.StringIO()):
                runner.main()
            opened.assert_called_once()
            self.assertTrue(transport.closed)
            self.assertEqual(cache_entries,[True,False]*31)
            rows=[json.loads(x) for x in (out/'benchmark/samples.jsonl').read_text().splitlines()]
            self.assertEqual(len(rows),28)
            for row in rows:
                result=row['result']
                self.assertEqual(result['request']['generated_tokens'],2)
                self.assertEqual(len(result['token_ids']),2)
                self.assertEqual(len(result['calls']),2 if row['backend']=='fpga' else 0)
                if row['backend']=='fpga':
                    self.assertEqual([r['query_start'] for r in result['calls']],[0,2])
                    self.assertEqual([r['kv_length'] for r in result['calls']],[2,3])
            summary=json.loads((out/'summary.json').read_text())
            self.assertEqual(summary['status'],'completed_measurement')
            self.assertFalse(summary['benchmark']['fair_benchmark_accepted'])
            self.assertEqual(model.config._attn_implementation,'eager')

    def test_request_timing_includes_host_gaps_and_prefill(self):
        from types import SimpleNamespace
        def model(*args,**kwargs):
            return SimpleNamespace(logits=torch.tensor([[[0.,1.]]]),past_key_values=None)
        measurement={}
        # request start, then model start/end and token selection per step.
        with patch('run_pretrained_fpga.time.perf_counter',side_effect=[0,1,3,4,5,8,10]):
            ids,_,times=trajectory(model,torch.tensor([[1]]),2,measurement=measurement)
        self.assertEqual(ids,[1,1]);self.assertEqual(times,[2,3])
        self.assertEqual(measurement['request_seconds'],10)
        self.assertEqual(measurement['ttft_seconds'],4)
        self.assertEqual(measurement['inter_token_seconds'],[6])
        self.assertEqual(measurement['generated_tokens_per_second'],0.2)
        self.assertFalse(measurement['fair_benchmark'])
        self.assertIsNone(measurement['hardware_execution_seconds'])
        with patch('run_pretrained_fpga.time.perf_counter',side_effect=[0,1,2,3]):
            single={};trajectory(model,torch.tensor([[1]]),1,[0],measurement=single)
        self.assertEqual(single['inter_token_seconds'],[])
        self.assertTrue(single['teacher_forced'])
        with self.assertRaises(ValueError):trajectory(model,torch.tensor([[1]]),0)
        with self.assertRaises(ValueError):trajectory(model,torch.tensor([[1]]),2,[1])
        with self.assertRaises(ValueError):trajectory(model,torch.tensor([[1]]),1,measurement=measurement)

    def test_native_and_adapter_dispatch(self):
        from transformers import Qwen3Config,Qwen3ForCausalLM
        from test_backend import EmulatedTransport
        from backend import AttentionBackend
        from transformers_adapter import TransformersAttentionAdapter
        torch.set_num_threads(2);torch.manual_seed(42)
        model=Qwen3ForCausalLM(Qwen3Config(vocab_size=64,hidden_size=32,intermediate_size=64,
            num_hidden_layers=2,num_attention_heads=2,num_key_value_heads=1,head_dim=16,
            _attn_implementation='eager')).eval()
        tokens=torch.tensor([[1,2,3,4,5]])
        ids,_,times=trajectory(model,tokens,3)
        backend=AttentionBackend(EmulatedTransport(),workspace_base=0,workspace_limit=24576)
        ad=TransformersAttentionAdapter(model,backend,numeric_policy='fp16-qk-fp32-v-flush-subnormals')
        with ad:actual,_,_=trajectory(model,tokens,3,ids)
        self.assertEqual(len(ad.records),6);self.assertEqual(len(times),3)
        self.assertEqual([r['query_length'] for r in ad.records],[5,5,1,1,1,1])
        # Software fixture must never be accepted as board evidence.
        with self.assertRaises(RuntimeError):summarize_calls(ad.records,6)
        self.assertEqual(len(actual),3)

if __name__=='__main__':unittest.main()
