"""Admission and stop-on-failure tests; mocked model subprocess, no device access."""
import hashlib,json,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import run_llama_extension as runner
from plan_context_extension import budget
from compare_prefix_model import prefix_budget

class Tests(unittest.TestCase):
    def fixture(self,root):
        runtime=root/'runtime';source=runtime/'examples/standard_attention/run_pretrained_fpga.py'
        source.parent.mkdir(parents=True);source.write_text('fixture source')
        digest=hashlib.sha256(source.read_bytes()).hexdigest();entries=[]
        mmio=runtime/'generators/fsa/python/fsa/xdma_mmio.py'
        mmio.parent.mkdir(parents=True);mmio.write_text('fixture MMIO')
        mmio_hash=hashlib.sha256(mmio.read_bytes()).hexdigest()
        for name,n,o in [('decode32-out16',32,16),('chat45-out16',45,16),('context256-out4',256,4),('context512-out4',512,4),('context1024-out4',1024,4)]:
            for mode in ('full','prefix'):
                out=runtime/(name+'-'+mode)
                cmd=['/fixture/python','-u',str(source),'--model','llama-instruct','--out',str(out),'--prompt','fixture','--new-tokens',str(o),'--snapshot','/fixture/snapshot','--exclusive-device-and-workspace']
                if mode=='prefix':cmd.append('--causal-prefix')
                if name.startswith('chat'):cmd.append('--chat-template')
                entries.append(dict(name=name,mode=mode,model='llama-instruct',out=str(out),input_tokens=n,output_tokens=o,prompt='fixture',prompt_token_ids=list(range(n)),command=cmd,per_trajectory_budget=(prefix_budget if mode=='prefix' else budget)(n,o,32,layers=16,head_dim=64)))
        plan=dict(status='planned_not_executed',device_access=False,model_revision='9213176726f574b556790deb65791e0c5aa438b6',runtime=str(runtime),runtime_source_hashes={str(source.relative_to(runtime)):digest},entries=entries)
        for n in (32,128):
            p=root/f'benchmark-in{n}-out4-full-attempt01';p.mkdir()
            (p/'provenance.json').write_text(json.dumps({'source_hashes':{'run_pretrained_fpga.py':digest},'mmio_module_sha256':mmio_hash}))
        return plan
    def test_rejections_never_launch(self):
        for kind in ('source','size','mode','existing','missing_prerequisite'):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);plan=self.fixture(root)
                if kind=='source':plan['runtime_source_hashes'][next(iter(plan['runtime_source_hashes']))]='bad'
                if kind=='size':plan['entries'][0]['input_tokens']=16
                if kind=='mode':plan['entries'][0]['command'].append('--causal-prefix')
                if kind=='existing':Path(plan['entries'][0]['out']).mkdir()
                path=root/'plan.json';path.write_text(json.dumps(plan))
                with patch.object(sys,'argv',['runner','--plan',str(path),'--benchmark-root',tmp,'--review-out',str(root/'review.json'),'--execute']),patch.object(runner,'compare_benchmark',side_effect=ValueError('missing prerequisite')),patch.object(runner.subprocess,'run') as launch:
                    with self.assertRaises(ValueError):runner.main()
                    launch.assert_not_called()
    def test_dry_run_and_failed_software_do_not_touch_board(self):
        for execute in (False,True):
            with self.subTest(execute=execute),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);plan=self.fixture(root);p=root/'plan.json';p.write_text(json.dumps(plan));review=root/'review.json'
                args=['runner','--plan',str(p),'--benchmark-root',tmp,'--review-out',str(review)]+(['--execute'] if execute else [])
                with patch.object(sys,'argv',args),patch.object(runner,'compare_benchmark',return_value={'status':'mocked_prerequisite'}),patch.object(runner.subprocess,'run',side_effect=subprocess.CalledProcessError(1,['fixture'])) as launch:
                    if execute:
                        with self.assertRaises(subprocess.CalledProcessError):runner.main()
                        self.assertEqual(launch.call_count,1)
                        self.assertIn('run_pretrained_emulation.py',launch.call_args.args[0][2])
                    else:runner.main();launch.assert_not_called()
                report=json.loads(review.read_text());self.assertFalse(report['device_access'])
                self.assertEqual(report['status'],'failed' if execute else 'prerequisites_checked')

if __name__=='__main__':unittest.main()
