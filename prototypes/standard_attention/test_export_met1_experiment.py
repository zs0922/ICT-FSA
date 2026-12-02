import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import export_met1_experiment as exporter


class Tests(unittest.TestCase):
    def fixture(self,root):
        implementation=root/'implementation';implementation.mkdir()
        (implementation/'design/obj').mkdir(parents=True)
        (implementation/'design/obj/post_route.dcp').write_bytes(b'mock-dcp-not-real')
        frozen=implementation/'frozen.v';frozen.write_text('input')
        (implementation/'inputs.json').write_text(json.dumps({'frozen.v':exporter.sha256(frozen)}))
        (implementation/'exit-code.txt').write_text('0\n')
        vivado=root/'mock-vivado';vivado.write_text('#!/bin/sh\nexit 99\n');vivado.chmod(0o755)
        return argparse.Namespace(implementation=implementation,out=root/'export',wait_seconds=0,
            source_commit='1'*40,hardware_source_commit='2'*40,vivado=str(vivado))

    def fake_run(self, mode, args):
        def run(command,**kwargs):
            if command[0]=='git':
                commit=command[-1].removesuffix('^{commit}')
                return subprocess.CompletedProcess(command,0,stdout=('3'*40 if commit=='HEAD' else commit)+'\n')
            self.assertEqual(command[0],args.vivado)
            if command[1:]==['-version']:
                return subprocess.CompletedProcess(command,0,stdout='MOCK VIVADO\n',stderr='')
            text=Path(command[4]).read_text()
            self.assertLess(text.index('report_timing_summary'),text.index('source [file join [file dirname [info script]]'))
            self.assertLess(text.index('source [file join [file dirname [info script]]'),text.index('write_bitstream $bit'))
            self.assertIn('Global setup/hold/pulse-width violation',text)
            if mode=='gate_failure':return subprocess.CompletedProcess(command,1)
            if mode!='no_bit':Path(command[-1]).write_bytes(b'mock-bit-not-real')
            if mode=='inputs_changed':(args.implementation/'frozen.v').write_text('mutated')
            if mode=='dcp_changed':(args.implementation/'design/obj/post_route.dcp').write_text('mutated')
            return subprocess.CompletedProcess(command,0)
        return run

    def test_success_and_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            args=self.fixture(Path(tmp))
            with patch.object(exporter.subprocess,'run',side_effect=self.fake_run('ok',args)):
                result=exporter.export(args)
            saved=json.loads((args.out/'experiment.json').read_text())
            self.assertEqual(saved,result)
            self.assertFalse(saved['release_approved'])
            self.assertEqual(saved['bitstream']['sha256'],exporter.sha256(args.out/exporter.BIT_NAME))
            self.assertEqual(saved['source']['implementation_driver_commit'],'1'*40)
            self.assertEqual(saved['source']['hardware_source_commit'],'2'*40)
            self.assertEqual(saved['source']['export_tool_commit'],'3'*40)
            self.assertEqual((args.out/'exit-code.txt').read_text(),'0\n')
            for line in (args.out/'SHA256SUMS').read_text().splitlines():
                digest,name=line.split('  ',1)
                self.assertEqual(digest,exporter.sha256(args.out/name))
            with self.assertRaises(FileExistsError):exporter.export(args)

    def test_failure_no_success_manifest(self):
        for mode in ('gate_failure','inputs_changed','dcp_changed','no_bit'):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as tmp:
                args=self.fixture(Path(tmp))
                with patch.object(exporter.subprocess,'run',side_effect=self.fake_run(mode,args)):
                    with self.assertRaises(RuntimeError):exporter.export(args)
                self.assertFalse((args.out/'experiment.json').exists())
                self.assertEqual((args.out/'exit-code.txt').read_text(),'1\n')
                self.assertTrue((args.out/'error.log').is_file())

    def test_preflight_failure_never_invokes_vivado(self):
        for mode in ('failed','missing_exit','input_changed'):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as tmp:
                args=self.fixture(Path(tmp))
                if mode=='failed':(args.implementation/'exit-code.txt').write_text('1')
                elif mode=='missing_exit':(args.implementation/'exit-code.txt').unlink()
                else:(args.implementation/'frozen.v').write_text('changed')
                with patch.object(exporter.subprocess,'run',side_effect=self.fake_run('ok',args)) as run:
                    with self.assertRaises(RuntimeError):exporter.export(args)
                self.assertFalse(any('-mode' in call.args[0] for call in run.call_args_list))
                self.assertTrue((args.out/'launch.json').exists())
                self.assertFalse((args.out/'experiment.json').exists())

    def test_freezes_before_wait_and_does_not_reread_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);args=self.fixture(root)
            repo=root/'checkout'
            for relative in ('scripts/ict/export.tcl','prototypes/standard_attention/audit_reset_domains.tcl'):
                target=repo/relative;target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes((exporter.ROOT/relative).read_bytes())
            def waiting(*unused):
                self.assertTrue((args.out/'launch.json').is_file())
                self.assertTrue((args.out/'export_met1_experiment.frozen.py').is_file())
                (repo/'scripts/ict/export.tcl').write_text('changed during long wait')
                (repo/'prototypes/standard_attention/audit_reset_domains.tcl').write_text('changed audit')
            with patch.object(exporter,'ROOT',repo), \
                 patch.object(exporter,'wait_for_implementation',side_effect=waiting), \
                 patch.object(exporter.subprocess,'run',side_effect=self.fake_run('ok',args)):
                exporter.export(args)
            self.assertIn('RESET_DOMAIN_PASS',(args.out/'audit_reset_domains.tcl').read_text())
            self.assertIn('Global setup/hold/pulse-width violation',(args.out/'export.tcl').read_text())

    def test_wait_is_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            args=self.fixture(Path(tmp));(args.implementation/'exit-code.txt').unlink()
            with patch.object(exporter.time,'monotonic',side_effect=[0.,0.,3.]),patch.object(exporter.time,'sleep') as sleep:
                with self.assertRaises(RuntimeError):exporter.wait_for_implementation(args.implementation,2)
            sleep.assert_called_once_with(2.)

if __name__=='__main__':unittest.main()
