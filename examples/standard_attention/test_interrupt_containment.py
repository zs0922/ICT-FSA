"""Catchable Python interruption tests; no signals sent and no board touched."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import torch
from backend import AttentionBackend
from test_backend import EmulatedTransport
import test_xdma_transport as transport_fixtures
import test_adapter_rejection as adapter_fixtures
from transformers_adapter import TransformersAttentionAdapter
from run_board_attention import main as board_main, digest
from benchmark_requests import run_pairs


class InterruptTests(unittest.TestCase):
    def test_inflight_and_grouped_reuse_forbidden(self):
        for stage in ('upload','shadow','start','poll','download'):
            for error in (KeyboardInterrupt, SystemExit):
                with self.subTest(stage=stage,error=error):
                    t=EmulatedTransport();b=AttentionBackend(t,workspace_base=0,workspace_limit=24576)
                    q=torch.ones(1,4,1,16).half();k=torch.ones(1,1,1,16).half()
                    methods={name:getattr(t,name) for name in ('upload','write32','read32','download')}
                    events=[]
                    def wrap(name):
                        def call(*args):
                            events.append((name,args[0]))
                            fail=((stage=='upload' and name=='upload' and t.starts==2)
                               or (stage=='shadow' and name=='write32' and args[0]==0x9080 and t.starts==2)
                               or (stage=='poll' and name=='read32' and args[0]==0x9008 and t.starts==3)
                               or (stage=='download' and name=='download' and t.starts==3))
                            if fail:raise error('injected catchable interruption')
                            result=methods[name](*args)
                            if stage=='start' and name=='write32' and args==(0x900c,1) and t.starts==3:
                                raise error('interrupted after accepted START')
                            return result
                        return call
                    for name in methods:setattr(t,name,wrap(name))
                    with self.assertRaises(error):b.grouped_attention(q,k,k.float())
                    self.assertTrue(b.poisoned);self.assertFalse(b.lock.locked())
                    self.assertEqual(t.starts,2 if stage in ('upload','shadow') else 3)
                    if stage in ('start','poll'):
                        self.assertTrue(b.port.poisoned);self.assertEqual(b.port.inflight.job_id,3)
                    before=list(events)
                    with self.assertRaises(RuntimeError):b.grouped_attention(q,k,k.float())
                    with self.assertRaises(RuntimeError):b.attention(q[0,0],k[0,0],k[0,0].float())
                    self.assertEqual(events,before)

    def test_adapter_interrupt_restores_registry_but_keeps_poison(self):
        from transformers.modeling_utils import ALL_ATTENTION_FUNCTIONS
        model=adapter_fixtures.Model().eval();backend=adapter_fixtures.Backend()
        adapter=TransformersAttentionAdapter(model,backend,numeric_policy='fp16-qk-fp32-v-flush-subnormals')
        inputs=adapter_fixtures.AdapterRejectionTests().inputs()
        with patch.object(backend,'grouped_attention',side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt),adapter,torch.no_grad():adapter(model,*inputs,scaling=.25)
        self.assertTrue(adapter.poisoned);self.assertNotIn(adapter.name,ALL_ATTENTION_FUNCTIONS)
        self.assertEqual(model.config._attn_implementation,'eager')

    def test_runner_records_interrupt_without_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);bit=root/'bit';bit.write_bytes(b'fixture');mmio=root/'mmio';mmio.write_text('fixture')
            args=['--bitstream',str(bit),'--confirm-loaded-bit-sha256',digest(bit),
                  '--exclusive-device-and-workspace','--device','xdma0','--bdf','0000:18:00.0',
                  '--mmio-module',str(mmio),'--workspace-base','0','--out',str(root/'out')]
            with patch('run_board_attention.XDMATransport') as transport,patch('run_board_attention.AttentionBackend') as backend:
                backend.return_value.attention.side_effect=KeyboardInterrupt('fixture')
                with self.assertRaises(KeyboardInterrupt):board_main(args)
                backend.return_value.attention.assert_called_once();transport.return_value.close.assert_called_once()
                s=json.loads((root/'out/summary.json').read_text())
                self.assertEqual(s['status'],'failed');self.assertFalse(s['workspace_reusable'])
                self.assertIn('KeyboardInterrupt',s['error'])

    def test_benchmark_stops_and_records_interrupt(self):
        with tempfile.TemporaryDirectory() as tmp:
            native=lambda: {'fixture':True}
            def fpga():raise KeyboardInterrupt('fixture')
            with self.assertRaises(KeyboardInterrupt):run_pairs(native,fpga,Path(tmp)/'out',warmups=3,repetitions=10)
            rows=[json.loads(x) for x in (Path(tmp)/'out/samples.jsonl').read_text().splitlines()]
            self.assertEqual(len(rows),2);self.assertEqual(rows[-1]['status'],'failed')
            self.assertIn('KeyboardInterrupt',rows[-1]['error'])


class TransportInterruptTests(unittest.TestCase):
    transport = transport_fixtures.Tests.transport
    def test_interrupt_io_poisons_transport(self):
        for op in ('pread','pwrite'):
            with self.subTest(op=op):
                t=self.transport()
                with patch('xdma_transport.os.'+op,side_effect=KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        if op=='pread':t.download(0,32)
                        else:t.upload(0,b'x'*32)
                self.assertTrue(t.poisoned)
                with self.assertRaises(RuntimeError):t.download(0,32)

if __name__=='__main__':torch.set_num_threads(1);unittest.main()
