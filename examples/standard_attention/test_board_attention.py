"""Software-only runner checks: never opens a device."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import json
import torch
from run_board_attention import cases,reference,check_result,main,digest

class Tests(unittest.TestCase):
    def test_shapes_and_reference(self):
        values=list(cases());self.assertEqual(len(values),8)
        self.assertEqual({c['q'].shape[1] for c in values},{16,64,128})
        for c in values:
            ref=reference(c);self.assertTrue(torch.isfinite(ref).all())
            if len(c['k']) and c['causal'] and c['query_start']==0:
                torch.testing.assert_close(ref[0],c['v'][0].double())
        self.assertEqual(float(reference(values[-1]).abs().max()),0)
    def test_completion_and_numeric_rejections(self):
        c=next(cases());out=reference(c).float()
        trace=dict(execution='software-protocol-emulation',submitted_tiles=4,completed_tiles=4)
        with self.assertRaisesRegex(RuntimeError,'non-XDMA'):check_result(c,out,trace)
        trace['execution']='xdma-sa01-unverified-image'
        self.assertTrue(check_result(c,out,trace)[1])
        self.assertFalse(check_result(c,out+1,trace)[1])
        trace['completed_tiles']=3
        with self.assertRaisesRegex(RuntimeError,'incomplete'):check_result(c,out,trace)
    def test_dry_run_never_constructs_transport_and_preserves_directory(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);bit=root/'not-a-bit.fixture';bit.write_bytes(b'fixture only')
            mmio=root/'mmio.fixture';mmio.write_text('not imported')
            args=['--bitstream',str(bit),'--confirm-loaded-bit-sha256',digest(bit),
                  '--exclusive-device-and-workspace','--device','xdma0','--bdf','0000:18:00.0',
                  '--mmio-module',str(mmio),'--workspace-base','0','--out',str(root/'out'),'--dry-run']
            with patch('run_board_attention.XDMATransport',side_effect=AssertionError('device access')) as opened:
                main(args);opened.assert_not_called()
                self.assertEqual(json.loads((root/'out/summary.json').read_text())['fpga_calls'],0)
                with self.assertRaises(FileExistsError):main(args)

    def test_device_failure_is_preserved_without_retry(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);bit=root/'not-a-bit.fixture';bit.write_bytes(b'fixture only')
            mmio=root/'mmio.fixture';mmio.write_text('not imported')
            args=['--bitstream',str(bit),'--confirm-loaded-bit-sha256',digest(bit),
                  '--exclusive-device-and-workspace','--device','xdma0','--bdf','0000:18:00.0',
                  '--mmio-module',str(mmio),'--workspace-base','0','--out',str(root/'out')]
            with patch('run_board_attention.XDMATransport') as transport, patch('run_board_attention.AttentionBackend') as backend:
                backend.return_value.attention.side_effect=OSError('simulated DMA failure')
                with self.assertRaises(OSError):main(args)
                backend.return_value.attention.assert_called_once()
                transport.return_value.close.assert_called_once()
                result=json.loads((root/'out/summary.json').read_text())
                self.assertEqual(result['status'],'failed')
                self.assertFalse(result['workspace_reusable'])
                self.assertTrue((root/'out/inputs.pt').is_file())

if __name__=='__main__':
    torch.set_num_threads(1);unittest.main()
