"""Protect venv entrypoint identity; no weights or board access."""
import hashlib,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import plan_llama_extension as planner

class Tests(unittest.TestCase):
    def test_venv_python_symlink_is_not_resolved(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);runtime=r/'runtime';(runtime/'examples/standard_attention').mkdir(parents=True)
            mmio=runtime/'generators/fsa/python/fsa/xdma_mmio.py';mmio.parent.mkdir(parents=True);mmio.touch()
            python=r/'venv/bin/python';python.parent.mkdir(parents=True);python.symlink_to(sys.executable)
            bit=r/'image.bit';bit.write_bytes(b'fixture');out=r/'plan.json'
            argv=['planner','--runtime',str(runtime),'--snapshot',str(r/'snapshot'),'--bitstream',str(bit),'--results-root',str(runtime/'outputs'),'--out',str(out),'--python',str(python),'--device','xdma0','--bdf','0000:18:00.0','--bit-sha256',hashlib.sha256(bit.read_bytes()).hexdigest()]
            with patch.object(sys,'argv',argv),patch.object(planner,'validate_snapshot',return_value=({'revision':'fixture'},{})),patch('transformers.AutoTokenizer.from_pretrained'),patch.object(planner,'make_entries',return_value=[]) as build:
                planner.main()
            self.assertEqual(build.call_args.args[3],python)
            self.assertNotEqual(build.call_args.args[3],python.resolve())
            self.assertFalse(json.loads(out.read_text())['device_access'])

if __name__=='__main__':unittest.main()
