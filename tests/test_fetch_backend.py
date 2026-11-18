"""Mock transport evidence only; never asserts FPGA numerical correctness."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'generators/fsa/python'),str(ROOT/'generators/easyfloat')]
from fsa.fetch_backend import FetchFPGA, FetchBackend, CAPABILITY, RESERVATION
from fsa.attention_backend import FsaBackend
from test_attention_plans import CFG, FakeTransport

class MMIO:
    def __init__(self, events):
        self.events=events;self.reg={0x50:CAPABILITY,8:0,0x44:0};self.bad=False
    def dev_mmio_read(self,a): return self.reg.get(a,0)
    def dev_mmio_write(self,a,v):
        self.events.append(('reg',a,v));self.reg[a]=v
        if a==4:
            self.reg.update({8:2,0x44:4 if self.bad else 2,0x48:self.reg[0x40],28:self.reg[0x40],12:15000})

class FetchTests(unittest.TestCase):
    def setUp(self):
        self.events=[];self.engine=FetchFPGA.__new__(FetchFPGA)
        self.engine.__dict__.update(mem_base=0,mem_end=2*RESERVATION,instruction_address=RESERVATION,
            STATE_OFFSET=8,SET_ACTIVE_OFFSET=4,closed=False,failed=False,timeout_s=1,submitted_tasks=0,read_fd=8,write_fd=9,MMIO=MMIO(self.events))
        self.kernel=NS(encoded_words=(1,2,3),encoded_bytes=b'\1\0\0\0\2\0\0\0\3\0\0\0',
            input=[NS(data_ptr=0,size=32,data=bytes(32))],output=NS(data_ptr=64,size=32,data=None))
        self.patches=[patch('fsa.fetch_backend.os.lseek',side_effect=lambda fd,addr,whence:self.events.append(('seek',addr))),
            patch('fsa.fetch_backend.os.write',side_effect=self.write),patch('fsa.fetch_backend.os.read',return_value=bytes(32))]
        for p in self.patches:p.start()
    def tearDown(self):
        for p in self.patches:p.stop()
    def write(self,fd,data):self.events.append(('upload',len(data)));return len(data)
    def test_repeated_jobs_and_upload_before_start(self):
        for _ in range(3):
            self.events.clear();_,record=self.engine.execute(self.kernel)
            start=next(i for i,e in enumerate(self.events) if e[:2]==('reg',4))
            uploads=[i for i,e in enumerate(self.events) if e[0]=='upload']
            self.assertEqual(len(uploads),2);self.assertLess(max(uploads),start)
            self.assertEqual(record['instruction_upload_bytes'],32)
            self.assertEqual(record['hardware_ms'],0.1)
            self.assertIn('instruction_upload_s',record['timings'])
        self.assertEqual(self.engine.submitted_tasks,3)
    def test_overlap_rejected_before_io(self):
        self.kernel.output.data_ptr=RESERVATION
        with self.assertRaises(ValueError):self.engine.execute(self.kernel)
        self.assertEqual(self.events,[]);self.assertFalse(self.engine.failed)
        self.assertEqual(self.engine.last_record["status"],"rejected_before_io")
    def test_bad_payload_rejected_before_io(self):
        self.kernel.encoded_bytes=bytes(12)
        with self.assertRaises(ValueError):self.engine.execute(self.kernel)
        self.assertEqual(self.events,[])
    def test_short_upload_never_starts_and_poisons(self):
        with patch('fsa.fetch_backend.os.write',return_value=1):
            with self.assertRaises(IOError):self.engine.execute(self.kernel)
        self.assertFalse(any(e[:2]==('reg',4) for e in self.events))
        with self.assertRaises(RuntimeError):self.engine.execute(self.kernel)
    def test_fault_poisons(self):
        self.engine.MMIO.bad=True
        with self.assertRaises(RuntimeError):self.engine.execute(self.kernel)
        self.assertTrue(self.engine.failed)
    def test_wrong_capability_no_writes(self):
        self.engine.MMIO.reg[0x50]=0
        with self.assertRaises(RuntimeError):self.engine.execute(self.kernel)
        self.assertEqual(self.events,[])
    def test_mmio_pair_uses_same_image_and_selects_mode_first(self):
        self.engine.submission='mmio'
        def execute(engine,kernel):
            self.assertEqual(self.engine.MMIO.reg[0x34],0)
            self.assertIs(kernel,self.kernel)
            return kernel.output,dict(timings={})
        with patch('fsa.attention_backend.PersistentFPGA.execute',new=execute):
            _,record=self.engine.execute(self.kernel)
        self.assertEqual(self.events,[('reg',0x34,0)])
        self.assertEqual(record['timings']['instruction_upload_s'],0)
    def test_short_read_poisons(self):
        with patch('fsa.fetch_backend.os.read',return_value=b'x'):
            with self.assertRaises(IOError):self.engine.execute(self.kernel)
        self.assertTrue(self.engine.failed)
    def test_emission_mismatch_blocks_output_read(self):
        original=self.engine.MMIO.dev_mmio_write
        def write(a,v):
            original(a,v)
            if a==4:self.engine.MMIO.reg[0x48]-=1
        self.engine.MMIO.dev_mmio_write=write
        with patch('fsa.fetch_backend.os.read') as read:
            with self.assertRaises(RuntimeError):self.engine.execute(self.kernel)
            read.assert_not_called()
        self.assertTrue(self.engine.failed)
    def test_deadline_poisons(self):
        self.engine.timeout_s=0
        with self.assertRaises(TimeoutError):self.engine.execute(self.kernel)
        self.assertTrue(self.engine.failed)
    def test_old_export_rejected_before_device_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/'experiment.json').write_text(json.dumps(dict(profile='A150-APB100',clock_mhz=150,status='exported')))
            with patch.object(FetchBackend,'_make_engine') as engine:
                with self.assertRaises(ValueError):
                    FetchBackend(export=tmp,device='mock',bdf='mock',loaded_confirmation='mock')
                engine.assert_not_called()
    def test_safe_plan_is_separate_and_has_output_fences(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg=Path(tmp)/'config.json';cfg.write_text(json.dumps(CFG))
            with patch.object(FetchBackend,'_verify_export',return_value=cfg),patch.object(FetchBackend,'_make_engine',return_value=FakeTransport()),patch.object(FsaBackend,'_verify_export',return_value=cfg),patch.object(FsaBackend,'_make_engine',return_value=FakeTransport()):
                kw=dict(export='mock',device='mock',bdf='mock',loaded_confirmation='mock')
                a=FsaBackend(**kw).prepare(32,32);b=FetchBackend(**kw).prepare(32,32)
                self.assertNotEqual(a.key,b.key);self.assertEqual(len(b.words)-len(a.words),2)

if __name__=='__main__':unittest.main()
