"""Runner opt-in tests with fake model trajectories/transports; never access FPGA.

The actual runner module is loaded with lightweight dependency stubs. No Torch
or Transformers import, pretrained model load, tokenization, descriptor submission
or device open occurs. These are control-flow tests, not numerical/board tests.
"""
import contextlib
import io
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace, ModuleType
from unittest.mock import patch

class FakeTokens:
    shape = (1, 2)
    def tolist(self): return [[1, 2]]


class FakeLogits:
    def __sub__(self, other): return self
    def abs(self): return self
    def max(self): return 0.0
    def mean(self): return 0.0
    def argmax(self): return 1


def load_runner_with_stubs():
    """Execute the real runner source while isolating heavyweight dependencies."""
    torch = ModuleType('torch')
    torch.__version__ = 'mock-only'
    torch.set_num_threads = lambda _: None
    torch.manual_seed = lambda _: None
    torch.float32 = 'mock-fp32'
    torch.save = lambda *args: None
    torch.tensor = lambda *args: FakeTokens()
    transformers = ModuleType('transformers')
    transformers.__version__ = '4.51.3'
    transformers.AutoTokenizer = SimpleNamespace(from_pretrained=lambda *a, **k: None)
    transformers.AutoModelForCausalLM = SimpleNamespace(from_pretrained=lambda *a, **k: None)
    backend = ModuleType('backend')
    backend.AttentionBackend = lambda *a, **k: None
    adapter = ModuleType('transformers_adapter')
    adapter.TransformersAttentionAdapter = lambda *a, **k: None
    transport = ModuleType('xdma_transport')
    transport.XDMATransport = lambda *a, **k: None
    emulation = ModuleType('run_pretrained_emulation')
    emulation.MODELS = {'qwen3': ('qwen3_snapshot.json', {})}
    emulation.prompt_tokens = lambda *a, **k: FakeTokens()
    stubs = {'torch': torch, 'transformers': transformers, 'backend': backend,
             'transformers_adapter': adapter, 'xdma_transport': transport,
             'run_pretrained_emulation': emulation}
    spec = importlib.util.spec_from_file_location('metrics_runner_controlflow_fixture',
             Path(__file__).with_name('run_pretrained_fpga.py'))
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, stubs):
        spec.loader.exec_module(module)
    return module, stubs


runner, STUBS = load_runner_with_stubs()


class FakeWindow:
    def __init__(self, client):
        self.client, self.report, self.capture_error = client, None, None

    def __enter__(self):
        self.client.started += 1
        return self

    def __exit__(self, kind, exc, traceback):
        self.client.stopped += 1
        self.report = {'mock_only': True, 'partial': exc is not None,
                       'host_timing_seconds': {'start_seconds': .01, 'stop_seconds': .02,
                                               'snapshot_read_seconds': .03}}
        return False


class FakeMetrics:
    def __init__(self, *args, **kwargs):
        self.started = self.stopped = 0

    def measure(self):
        return FakeWindow(self)


class FakeAdapter:
    def __init__(self, *args, **kwargs):
        self.records = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class Tests(unittest.TestCase):
    def test_options_require_explicit_frequency_source(self):
        runner.validate_device_metrics_options(False, None, None)
        runner.validate_device_metrics_options(True, 150e6, 'mock clock report')
        for hz, source in ((None, None), (0, 'x'), (float('nan'), 'x'),
                           (float('inf'), 'x'), (True, 'x'), (150e6, ''), (150e6, None)):
            with self.assertRaises(ValueError):
                runner.validate_device_metrics_options(True, hz, source)
        for hz, source in ((150e6, None), (None, 'unused')):
            with self.assertRaises(ValueError):
                runner.validate_device_metrics_options(False, hz, source)

    def test_default_helper_does_no_metrics_work(self):
        records = []
        value = runner.measured_device_request(lambda: 42, client=None, records=records, label='CPU/default')
        self.assertEqual(value, 42)
        self.assertEqual(records, [])

    def test_one_whole_request_and_failure_records(self):
        client = FakeMetrics()
        records = []
        calls = []
        value = runner.measured_device_request(lambda: (calls.append(1), 42)[1],
                                               client=client, records=records, label='one request')
        self.assertEqual(value, 42)
        self.assertEqual(calls, [1])
        self.assertEqual((client.started, client.stopped), (1, 1))
        self.assertTrue(records[0]['workload_returned'])
        self.assertIsNone(records[0]['hardware_compute_seconds'])
        error = TimeoutError('unfinished DMA remains owned')
        def failed():
            raise error
        with self.assertRaises(TimeoutError) as caught:
            runner.measured_device_request(failed, client=client, records=records, label='failed request')
        self.assertIs(caught.exception, error)
        self.assertFalse(records[1]['workload_returned'])
        self.assertTrue(records[1]['report']['partial'])
        self.assertEqual(records[1]['invocation_status'], 'failed')
        self.assertEqual((client.started, client.stopped), (2, 2))

    def test_journal_persists_first_window_before_later_exception(self):
        client = FakeMetrics()
        records = []
        with tempfile.TemporaryDirectory() as tmp:
            journal = Path(tmp) / 'device-metrics.jsonl'
            journal.touch(exist_ok=False)
            runner.measured_device_request(lambda: 42, client=client, records=records,
                                           label='first', journal_path=journal)
            # No runner finally/summary has executed: first line is already visible.
            first = [json.loads(line) for line in journal.read_text().splitlines()]
            self.assertEqual(len(first), 1)
            self.assertEqual(first[0]['request_label'], 'first')
            self.assertTrue(first[0]['workload_returned'])
            def later():
                self.assertEqual(len(journal.read_text().splitlines()), 1)
                raise TimeoutError('later request failed')
            with self.assertRaisesRegex(TimeoutError, 'later request failed'):
                runner.measured_device_request(later, client=client, records=records,
                                               label='later', journal_path=journal)
            rows = [json.loads(line) for line in journal.read_text().splitlines()]
            self.assertEqual([r['window_index'] for r in rows], [0, 1])
            self.assertEqual([r['request_label'] for r in rows], ['first', 'later'])
            self.assertTrue(rows[1]['report']['partial'])

    def test_journal_error_preserves_workload_exception_and_secondary_detail(self):
        records = []
        error = TimeoutError('workload still active')
        def failed():
            raise error
        with patch.object(runner, 'append_device_metrics_journal',
                          side_effect=OSError('injected disk failure')) as append:
            with self.assertRaises(TimeoutError) as caught:
                runner.measured_device_request(failed, client=FakeMetrics(), records=records,
                                               label='failed', journal_path='unused fixture')
        self.assertIs(caught.exception, error)
        append.assert_called_once()
        self.assertIn('injected disk failure', records[0]['journal_error'])
        self.assertIn('workload still active', records[0]['error'])
        self.assertTrue(records[0]['report']['partial'])

    def test_journal_error_after_success_is_not_hidden_or_retried(self):
        records = []
        with patch.object(runner, 'append_device_metrics_journal',
                          side_effect=OSError('cannot persist')) as append:
            with self.assertRaisesRegex(OSError, 'cannot persist'):
                runner.measured_device_request(lambda: 42, client=FakeMetrics(), records=records,
                                               label='computed', journal_path='unused fixture')
        append.assert_called_once()
        self.assertTrue(records[0]['workload_returned'])
        self.assertIn('cannot persist', records[0]['journal_error'])

    def run_main(self, out, *, enabled=False, dry=False, pairs=0, fail_fpga=False):
        mmio = out.parent / 'fixture-mmio.py'
        mmio.touch()
        args = ['runner', '--snapshot', str(out.parent), '--out', str(out), '--bitstream', str(out.parent),
                '--confirm-loaded-bit-sha256', '0' * 64, '--exclusive-device-and-workspace',
                '--device', 'xdma0', '--bdf', '0000:18:00.0', '--mmio-module', str(mmio),
                '--workspace-base', '0', '--new-tokens', '1', '--benchmark-pairs', str(pairs)]
        if enabled:
            args += ['--device-metrics', '--metrics-clock-hz', '150000000',
                     '--metrics-clock-source', 'mock fixture clock only']
        if dry:
            args += ['--dry-run']
        model = SimpleNamespace(config=SimpleNamespace(num_hidden_layers=1))
        model.eval = lambda: model
        tokenizer = SimpleNamespace(decode=lambda ids: str(ids))
        transport = SimpleNamespace(closed=False)
        transport.close = lambda: setattr(transport, 'closed', True)
        backend = SimpleNamespace(port=SimpleNamespace(base=0x9000))
        client = FakeMetrics()
        call_count = [0]
        def trajectory(*args, **kwargs):
            call_count[0] += 1
            if fail_fpga and client.started:
                raise TimeoutError('injected model request failure')
            kwargs['measurement'].update(mock_only=True)
            return [1], [FakeLogits()], [.1]
        with patch.dict(sys.modules, STUBS), patch.object(sys, 'argv', args), \
             patch.object(runner, 'validate_inputs', return_value={}), \
             patch.object(runner.AutoTokenizer, 'from_pretrained', return_value=tokenizer), \
             patch.object(runner.AutoModelForCausalLM, 'from_pretrained', return_value=model), \
             patch.object(runner, 'prompt_tokens', return_value=FakeTokens()), \
             patch.object(runner, 'XDMATransport', return_value=transport) as opened, \
             patch.object(runner, 'AttentionBackend', return_value=backend), \
             patch.object(runner, 'DeviceMetrics', return_value=client) as probed, \
             patch.object(runner, 'TransformersAttentionAdapter', FakeAdapter), \
             patch.object(runner, 'trajectory', side_effect=trajectory), \
             patch.object(runner, 'summarize_calls', return_value={'mock_only': True}), \
             contextlib.redirect_stdout(io.StringIO()):
            if fail_fpga:
                with self.assertRaisesRegex(TimeoutError, 'injected model request failure'):
                    runner.main()
            else:
                runner.main()
        return opened, probed, client, transport, call_count[0]

    def test_dry_run_with_metrics_has_zero_device_access(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'run'
            opened, probed, client, transport, calls = self.run_main(out, enabled=True, dry=True)
            opened.assert_not_called()
            probed.assert_not_called()
            self.assertEqual(client.started, 0)
            self.assertEqual(calls, 0)
            self.assertFalse((out / 'device-metrics.json').exists())
            self.assertFalse((out / 'device-metrics.jsonl').exists())
            self.assertFalse(json.loads((out / 'summary.json').read_text())['device_access'])

    def test_default_trajectory_path_never_probes_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'run'
            opened, probed, client, transport, calls = self.run_main(out)
            probed.assert_not_called()
            self.assertFalse(opened.call_args.kwargs['enable_metrics'])
            self.assertEqual(client.started, 0)
            self.assertEqual(calls, 3)
            self.assertTrue(transport.closed)
            self.assertFalse((out / 'device-metrics.json').exists())
            self.assertFalse((out / 'device-metrics.jsonl').exists())

    def test_fpga_only_windows_include_teacher_free_and_benchmark(self):
        for pairs in (0, 10):
            with self.subTest(pairs=pairs), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / 'run'
                opened, probed, client, transport, calls = self.run_main(out, enabled=True, pairs=pairs)
                probed.assert_called_once()
                self.assertTrue(opened.call_args.kwargs['enable_metrics'])
                expected = 2 + (14 if pairs else 0)
                self.assertEqual(client.started, expected)
                self.assertEqual(client.stopped, expected)
                self.assertEqual(calls, 3 + (28 if pairs else 0))
                data = json.loads((out / 'device-metrics.json').read_text())
                self.assertFalse(data['pure_hardware_compute_time'])
                self.assertEqual(len(data['records']), expected)
                journal = [json.loads(line) for line in (out / 'device-metrics.jsonl').read_text().splitlines()]
                self.assertEqual(journal, data['records'])
                self.assertEqual([r['request_label'] for r in data['records'][-2:]], ['teacher_forced', 'free'])
                self.assertTrue(all(r['workload_returned'] for r in data['records']))
                self.assertTrue(all(r['report']['mock_only'] for r in data['records']))
                provenance = json.loads((out / 'provenance.json').read_text())
                self.assertIn('device_metrics.py', provenance['source_hashes'])
                self.assertTrue(transport.closed)

    def test_failed_request_preserves_partial_metrics_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'run'
            _, _, client, transport, _ = self.run_main(out, enabled=True, fail_fpga=True)
            data = json.loads((out / 'device-metrics.json').read_text())
            self.assertEqual(len(data['records']), 1)
            journal = [json.loads(line) for line in (out / 'device-metrics.jsonl').read_text().splitlines()]
            self.assertEqual(journal, data['records'])
            record = data['records'][0]
            self.assertEqual(record['request_label'], 'teacher_forced')
            self.assertFalse(record['workload_returned'])
            self.assertTrue(record['report']['partial'])
            self.assertEqual((client.started, client.stopped), (1, 1))
            self.assertTrue(transport.closed)
            self.assertEqual(json.loads((out / 'summary.json').read_text())['status'], 'failed')


if __name__ == '__main__':
    unittest.main()
