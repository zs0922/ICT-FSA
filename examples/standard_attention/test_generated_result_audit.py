"""Saved-result corruption checks with synthetic records, no model/FPGA execution."""
import copy,unittest,json,tempfile,hashlib
from pathlib import Path
from unittest.mock import patch
import audit_generated_result as auditor
from generation_reference import SOURCES,validate_reference
import torch
from audit_generated_result import review_data

class Tests(unittest.TestCase):
    def fixture(self,mode='software'):
        p=dict(mode=mode,max_new_tokens=16,causal_prefix=False)
        n=dict(token_ids=[0],eos_token_ids=[0],input_tokens=2,max_new_tokens=16,attention_mask_explicit=True,stop_reason='eos')
        execution='xdma-sa01-unverified-image' if mode=='fpga' else 'software-protocol-emulation'
        counters=dict(submitted_tiles=1,completed_tiles=1,output_tiles=1,uploaded_bytes=2048,downloaded_bytes=1024)
        head=dict(execution=execution,schedule='full-grid',**counters)
        b=dict(execution=execution,heads=1,head_traces=[head],**counters)
        calls=[dict(layer=0,query_length=2,kv_length=2,query_start=0,backend=b)]
        t={k:[torch.tensor([[3.,0.,0.,0.]])] for k in ('native','native_repeat','backend')}
        s=dict(status='completed_numerical_measurement',token_ids_match=True,native_repeat_consistent=True,
            device_access_possible=mode=='fpga',prompt_token_ids=[[1,2]],same_context_logit_metrics=[dict(max_abs=0.,mean_abs=0.)],
            accounting=dict(attention_dispatches=1,fpga_calls=0,**counters),**{k:copy.deepcopy(n) for k in t})
        cfg=dict(num_hidden_layers=1,num_attention_heads=1,head_dim=16,vocab_size=4)
        return p,s,calls,t,cfg
    def test_fpga_wrapper_checks_reference_fingerprints_and_mmio_source(self):
        for kind in ('none','reference_status','fingerprint','mmio','missing_source','empty_sources','extra_source'):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);result=root/'fpga';reference=root/'software';result.mkdir();reference.mkdir()
                p,s,c,t,cfg=self.fixture('fpga');code=b'fixture code';mmio=b'fixture MMIO'
                p.update(model='fixture',repo='fixture/repo',revision='fixture',model_files={'weights':'sha'},torch='fixture',transformers='fixture',threads=4,prompt='fixture',chat_template=False,chat_template_date=None,numeric_policy='fixture',model_dtype='float32',native_attention='eager',rng_seed=42,cpu_execution={'threads':4},source_hashes={n:hashlib.sha256(code).hexdigest() for n in auditor.REQUIRED_SOURCES | {'fixture.json'}},mmio_module_sha256=hashlib.sha256(mmio).hexdigest(),reference_result=str(reference.resolve()))
                lock_bytes=json.dumps(dict(repo=p['repo'],revision=p['revision'],files=p['model_files'])).encode()
                p['source_hashes']['fixture.json']=hashlib.sha256(lock_bytes).hexdigest()
                rp=copy.deepcopy(p);rp['mode']='software';rs=copy.deepcopy(s);rs['device_access_possible']=False
                (reference/'provenance.json').write_text(json.dumps(rp));(reference/'summary.json').write_text(json.dumps(rs));torch.save(t,reference/'logits.pt')
                s['reference_check']=validate_reference(reference,p,s['native'],t['native'],s['prompt_token_ids'])
                if kind=='reference_status':s['reference_check']['status']='failed'
                if kind=='fingerprint':s['reference_check']['files']['logits.pt']='bad'
                if kind=='mmio':p['mmio_module_sha256']='bad'
                if kind=='missing_source':del p['source_hashes']['run_pretrained_generate.py']
                if kind=='empty_sources':p['source_hashes']={}
                if kind=='extra_source':p['source_hashes']['unexpected.py']=hashlib.sha256(code).hexdigest()
                (result/'provenance.json').write_text(json.dumps(p));(result/'summary.json').write_text(json.dumps(s));(result/'calls.json').write_text(json.dumps(c));torch.save(t,result/'logits.pt')
                def git(cmd,**kwargs):
                    if cmd[1]=='rev-parse':return 'a'*40+'\n'
                    if cmd[-1].endswith('fixture.json'):return lock_bytes
                    if cmd[-1].endswith('xdma_mmio.py'):return mmio
                    return code
                with patch.object(auditor,'MODELS',{'fixture':('fixture.json',cfg)}),patch.object(auditor.subprocess,'check_output',side_effect=git):
                    if kind=='none':self.assertEqual(auditor.audit(result,root,'fixture',reference)['status'],'fpga_generate_evidence_checked')
                    else:
                        with self.assertRaises(ValueError):auditor.audit(result,root,'fixture',reference)

    def test_balanced_total_cannot_hide_unbalanced_heads(self):
        p,s,c,t,cfg=self.fixture();cfg['num_attention_heads']=2;b=c[0]['backend']
        b['heads']=2;b['head_traces']=[copy.deepcopy(b['head_traces'][0]) for _ in range(2)]
        for key in ('submitted_tiles','completed_tiles','output_tiles','uploaded_bytes','downloaded_bytes'):
            b[key]*=2;s['accounting'][key]*=2
        self.assertEqual(review_data(p,s,c,t,cfg)['traffic']['tiles'],2)
        for key in ('submitted_tiles','completed_tiles'):
            b['head_traces'][0][key]+=1;b['head_traces'][1][key]-=1
        with self.assertRaisesRegex(ValueError,'per-layer/head traffic'):review_data(p,s,c,t,cfg)

    def test_valid_mode_and_rejected_saved_corruption(self):
        for mode in ('software','fpga'):
            for kind in ('none','eos','token','repeat','metric','layer','cache','heads','tile','output','bytes','execution','head_schedule'):
                with self.subTest(mode=mode,kind=kind):
                    p,s,c,t,cfg=self.fixture(mode)
                    if kind=='eos':s['backend']['stop_reason']='max_new_tokens'
                    if kind=='token':s['backend']['token_ids']=[1]
                    if kind=='repeat':t['native_repeat'][0][0,1]=.0001
                    if kind=='metric':s['same_context_logit_metrics'][0]['max_abs']=1.
                    if kind=='layer':c[0]['layer']=1
                    if kind=='cache':c[0]['kv_length']=3
                    if kind=='heads':c[0]['backend']['heads']=2
                    if kind=='tile':c[0]['backend']['completed_tiles']=2
                    if kind=='output':c[0]['backend']['head_traces'][0]['output_tiles']=0
                    if kind=='bytes':c[0]['backend']['uploaded_bytes']=4096
                    if kind=='execution':c[0]['backend']['execution']='unverified'
                    if kind=='head_schedule':c[0]['backend']['head_traces'][0]['schedule']='wrong'
                    if kind=='none':self.assertEqual(review_data(p,s,c,t,cfg)['attention_dispatches'],1)
                    else:
                        with self.assertRaises(ValueError):review_data(p,s,c,t,cfg)

if __name__=='__main__':unittest.main()
