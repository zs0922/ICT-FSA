import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path('examples/standard_attention').resolve()))
import run_pretrained_fpga as runner
fixture=Path('/tmp/fsa-qwen-board-runner-preflight-fixture/not-a-bitstream.fixture')
sys.argv=['preflight','--snapshot','/tmp/fsa-standard-hf-http/hub/models--Qwen--Qwen3-0.6B/snapshots/c1899de289a04d12100db370d81485cdf75e47ca',
'--out','/tmp/fsa-qwen-board-runner-preflight-fixture/output02','--bitstream',str(fixture),
'--confirm-loaded-bit-sha256',runner.sha256(fixture),'--exclusive-device-and-workspace',
'--device','xdma0','--bdf','0000:18:00.0','--mmio-module',str(Path('generators/fsa/python/fsa/xdma_mmio.py').resolve()),
'--workspace-base','0','--dry-run']
with patch.object(runner,'XDMATransport',side_effect=AssertionError('dry run opened hardware')) as transport:
    runner.main()
    assert transport.call_count==0
print('PASS: real pinned model loaded; zero transport construction; artifact is a test fixture, not a bitstream or programming confirmation')
