"""CPU-reference rejection gates and zero-backend launch regression."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import torch
import generation_reference as guard
import run_pretrained_generate as runner


def native():
    return dict(token_ids=[1,0],stop_reason='eos',eos_token_ids=[0],max_new_tokens=2,input_tokens=2,attention_mask_explicit=True)
def logits():return [torch.tensor([[0.,2.,1.,0.]]),torch.tensor([[2.,0.,0.,0.]])]

class Tests(unittest.TestCase):
    def fixture(self,root):
        p=dict(mode='software',model='fixture',repo='fixture/repo',revision='fixture',model_files={'config':'sha'},torch='2.6.0',transformers='4.51.3',threads=4,prompt='fixture',chat_template=False,chat_template_date=None,numeric_policy='fixture',max_new_tokens=2,model_dtype='float32',native_attention='eager',rng_seed=42,cpu_execution={'threads':4},source_hashes={k:'sha' for k in guard.SOURCES})
        s=dict(status='completed_numerical_measurement',device_access_possible=False,native_repeat_consistent=True,token_ids_match=True,accounting={'fpga_calls':0},prompt_token_ids=[[2,3]],native=native(),native_repeat=native())
        (root/'provenance.json').write_text(json.dumps(p));(root/'summary.json').write_text(json.dumps(s))
        torch.save(dict(native=logits(),native_repeat=logits()),root/'logits.pt')
        return p,s
    def test_repeat_checks_reject_small_delta_dtype_and_missing_steps(self):
        self.assertTrue(guard.native_consistency(native(),native(),logits(),logits())['passed'])
        for kind in ('delta','dtype','missing','nan','stop','empty'):
            a=logits();b=logits();n=native()
            if kind=='delta':b[0][0,0]+=.00001
            if kind=='dtype':b=[x.double() for x in b]
            if kind=='missing':b.pop()
            if kind=='nan':b[0][0,0]=float('nan')
            if kind=='stop':n['stop_reason']='max_new_tokens'
            if kind=='empty':a=b=[torch.empty(1,0),torch.empty(1,0)]
            self.assertFalse(guard.native_consistency(native(),n,a,b)['passed'],kind)
    def test_reference_metadata_and_raw_repeat_corruption_rejected(self):
        for kind in ('none','model','source','repeat_flag','saved_repeat','current_drift','prompt'):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);p,s=self.fixture(root);actual=logits();ids=[[2,3]]
                if kind=='model':p['model_files']={'different':'sha'}
                if kind=='source':p['source_hashes'][guard.SOURCES[0]]='bad'
                if kind=='repeat_flag':s['native_repeat_consistent']=False;(root/'summary.json').write_text(json.dumps(s))
                if kind=='saved_repeat':
                    data=torch.load(root/'logits.pt',weights_only=True);data['native_repeat'][0][0,0]+=.001;torch.save(data,root/'logits.pt')
                if kind=='current_drift':actual[0][0,0]+=.001
                if kind=='prompt':ids=[[2,2]]
                if kind=='none':self.assertEqual(guard.validate_reference(root,p,native(),actual,ids)['status'],'native_reference_bitwise_match')
                else:
                    with self.assertRaises(ValueError):guard.validate_reference(root,p,native(),actual,ids)
    def test_native_repeat_mismatch_prevents_any_backend_launch(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'out';a=logits();b=logits();b[0][0,0]+=.001
            argv=['runner','--mode','software','--model','llama-instruct','--snapshot',tmp,'--out',str(out),'--max-new-tokens','2']
            with patch.object(sys,'argv',argv),patch.object(runner,'validate_snapshot',return_value=({'repo':'fixture','revision':'fixture'},{})),patch.object(runner.AutoTokenizer,'from_pretrained'),patch.object(runner.AutoModelForCausalLM,'from_pretrained',return_value=SimpleNamespace(eval=lambda:object())),patch.object(runner,'prompt_tokens',return_value=torch.tensor([[2,3]])),patch.object(runner,'generate',side_effect=[dict(**native(),logits=a),dict(**native(),logits=b)]),patch('test_backend.EmulatedTransport') as software,patch('xdma_transport.XDMATransport') as hardware:
                with self.assertRaisesRegex(RuntimeError,'native CPU repeat mismatch'):runner.main()
                software.assert_not_called();hardware.assert_not_called()
            s=json.loads((out/'summary.json').read_text());self.assertFalse(s['device_access_possible']);self.assertFalse(s['native_repeat_consistent']);self.assertEqual(s['status'],'failed')
    def test_fpga_requires_reference_before_input_or_device_loading(self):
        args=['runner','--mode','fpga','--model','llama-instruct','--snapshot','/fixture','--out','/fixture/out','--bitstream','/fixture/bit','--confirm-loaded-bit-sha256','0'*64,'--device','xdma0','--bdf','0000:18:00.0','--mmio-module','/fixture/mmio.py']
        with patch.object(sys,'argv',args),patch.object(runner,'validate_inputs') as validate:
            with self.assertRaisesRegex(ValueError,'reference-result'):runner.main()
            validate.assert_not_called()

if __name__=='__main__':unittest.main()
