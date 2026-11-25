"""Snapshot identity checks only; no device or pretrained model execution."""
import json
import torch
from unittest.mock import Mock
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import run_pretrained_emulation as runner

class SnapshotTests(unittest.TestCase):
    def test_chat_template_tokens_are_used_without_retokenization(self):
        tok=Mock();tok.apply_chat_template.return_value=torch.tensor([[128000,128006,1,128007]])
        actual=runner.prompt_tokens(tok,"Hello",chat_template=True)
        tok.apply_chat_template.assert_called_once_with([{ "role":"user","content":"Hello"}],tokenize=True,add_generation_prompt=True,return_tensors="pt",date_string="26 Jul 2024")
        tok.assert_not_called()
        self.assertEqual(actual.tolist(),[[128000,128006,1,128007]])
        with self.assertRaises(ValueError):runner.prompt_tokens(tok," ",chat_template=True)
        tok.apply_chat_template.return_value=torch.empty((1,0),dtype=torch.long)
        with self.assertRaises(ValueError):runner.prompt_tokens(tok,"Hello",chat_template=True)

    def test_each_model_requires_exact_locked_files(self):
        for name,(lock_name,config) in runner.MODELS.items():
            with self.subTest(model=name), tempfile.TemporaryDirectory() as tmp:
                lock=json.loads(Path(runner.__file__).with_name(lock_name).read_text())
                snapshot=Path(tmp)/lock['revision'];snapshot.mkdir()
                for file in lock['files']:(snapshot/file).touch()
                (snapshot/'config.json').write_text(json.dumps(config))
                def digest(p):return lock['files'][p.name]
                with patch.object(runner,'file_sha256',side_effect=digest):
                    self.assertEqual(runner.validate_snapshot(snapshot,name)[0],lock)
                with patch.object(runner,'file_sha256',side_effect=lambda p:'0'*64 if p.name=='tokenizer.json' else digest(p)):
                    with self.assertRaisesRegex(ValueError,'SHA256'):runner.validate_snapshot(snapshot,name)
                (snapshot/'tokenizer.json').unlink()
                with patch.object(runner,'file_sha256',side_effect=digest):
                    with self.assertRaisesRegex(ValueError,'file set'):runner.validate_snapshot(snapshot,name)
    def test_deepseek_window_and_wrong_revision_rejected(self):
        lock=json.loads(Path(runner.__file__).with_name('deepseek_snapshot.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            snapshot=Path(tmp)/lock['revision'];snapshot.mkdir()
            config=dict(runner.MODELS['deepseek-qwen'][1],use_sliding_window=True)
            (snapshot/'config.json').write_text(json.dumps(config))
            with self.assertRaisesRegex(ValueError,'config'):runner.validate_snapshot(snapshot,'deepseek-qwen')
            with self.assertRaisesRegex(ValueError,'directory'):runner.validate_snapshot(Path(tmp),'deepseek-qwen')

if __name__=='__main__':unittest.main()
