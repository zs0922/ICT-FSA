"""Storage/close failure retention; fake transport, no device access."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from run_pretrained_generate import retain_and_close

class Tests(unittest.TestCase):
    def test_archive_failure_and_interrupt_still_close(self):
        for error in (OSError('disk full'),KeyboardInterrupt()):
            with self.subTest(error=type(error).__name__),tempfile.TemporaryDirectory() as tmp:
                out=Path(tmp);transport=Mock();summary={'status':'completed_numerical_measurement','device_access_possible':True}
                with patch('run_pretrained_generate.torch.save',side_effect=error):
                    with self.assertRaises(type(error)) as caught:retain_and_close(out,{'logits':'fixture'},[],summary,transport)
                self.assertIs(caught.exception,error);transport.close.assert_called_once()
                self.assertEqual(json.loads((out/'summary.json').read_text())['status'],'failed')
                self.assertFalse(json.loads((out/'summary.json').read_text())['workspace_reusable'])
                self.assertTrue((out/'calls.json').is_file())
    def test_primary_exception_survives_archive_and_close_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            primary=RuntimeError('original DMA failure');transport=Mock();transport.close.side_effect=OSError('close failure')
            with self.assertRaises(RuntimeError) as caught:
                try:raise primary
                finally:
                    with patch('run_pretrained_generate.torch.save',side_effect=OSError('disk full')):
                        retain_and_close(Path(tmp),{'logits':'fixture'},[],{'status':'failed'},transport,primary)
            self.assertIs(caught.exception,primary);transport.close.assert_called_once()
            self.assertTrue(any('logits' in note for note in primary.__notes__))
            self.assertTrue(any('transport close' in note for note in primary.__notes__))
    def test_final_summary_write_failure_still_closes(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp);transport=Mock();original=Path.write_text
            def write(path,*args,**kwargs):
                if path.name=='summary.json':raise OSError('summary failure')
                return original(path,*args,**kwargs)
            with patch.object(Path,'write_text',new=write),self.assertRaisesRegex(OSError,'summary failure'):
                retain_and_close(out,{},[],{'status':'completed_numerical_measurement'},transport)
            transport.close.assert_called_once()
            self.assertTrue((out/'calls.json').is_file())

if __name__=='__main__':unittest.main()
