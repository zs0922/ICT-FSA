import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import ict_cli as cli

class FormalDoctorTests(unittest.TestCase):
    optimized = {'driver': {'commands': {'verify': [['formal']]}}}
    def test_baseline_does_not_require_yosys(self):
        with patch.object(cli.shutil, 'which') as which:
            self.assertIsNone(cli.formal_tool_check({'driver': {'commands': {'build': []}}}))
            which.assert_not_called()
    def test_missing_default_tool(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(cli.shutil, 'which', return_value=None):
            row = cli.formal_tool_check(self.optimized)
        self.assertFalse(row['ok'])
        self.assertEqual(row['command'], 'yowasp-yosys')
        self.assertIn('formal-requirements.txt', row['recovery'])
    def test_explicit_path_and_success(self):
        with patch.dict(os.environ, {'YOSYS': '/formal/bin/yowasp-yosys'}), patch.object(cli.shutil, 'which', return_value='/formal/bin/yowasp-yosys'), patch.object(cli.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, 'Yosys 0.70')) as run:
            self.assertTrue(cli.formal_tool_check(self.optimized)['ok'])
            self.assertEqual(run.call_args.args[0], ['/formal/bin/yowasp-yosys', '-V'])
    def test_broken_executable_and_timeout(self):
        with patch.object(cli.shutil, 'which', return_value='/yosys'):
            with patch.object(cli.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1, 'failed')):
                self.assertFalse(cli.formal_tool_check(self.optimized)['ok'])
            with patch.object(cli.subprocess, 'run', side_effect=subprocess.TimeoutExpired('/yosys', 180)):
                self.assertFalse(cli.formal_tool_check(self.optimized)['ok'])
            with patch.object(cli.subprocess, 'run', side_effect=OSError('cannot execute')):
                self.assertFalse(cli.formal_tool_check(self.optimized)['ok'])
