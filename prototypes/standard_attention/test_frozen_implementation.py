"""Regression: editing a driver while its child runs must not alter the task."""
import json
import hashlib
from pathlib import Path
import tempfile
import threading
import time
import unittest
from run_frozen_implementation import run_frozen


class FrozenDriverTest(unittest.TestCase):
    def test_edit_during_child_wait_preserves_body_arguments_and_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evidence = root / 'evidence'
            evidence.mkdir()
            script = root / 'driver.sh'
            body = ('set -eu\nprintf ready > started\n'
                    'while [ ! -f release ]; do sleep 0.02; done\n'
                    'printf "%s\\n" "$0" "$1" > observed\nexit 7\n')
            script.write_text(body)
            results = []
            worker = threading.Thread(target=lambda: results.append(
                run_frozen(script, root, root, evidence)))
            worker.start()
            try:
                for _ in range(500):
                    if (root / 'started').exists():
                        break
                    time.sleep(0.01)
                self.assertTrue((root / 'started').exists())
                script.write_text('exit 99\n')
            finally:
                (root / 'release').touch()
                worker.join(10)
            self.assertFalse(worker.is_alive())
            self.assertEqual(results, [7])
            self.assertEqual((root / 'observed').read_text().splitlines(),
                             [str(script), str(root)])
            self.assertEqual((evidence / 'exit-code.txt').read_text(), '7\n')
            self.assertEqual(json.loads((evidence / 'launch.json').read_text())['sha256'],
                             hashlib.sha256(body.encode()).hexdigest())


if __name__ == '__main__':
    unittest.main()
