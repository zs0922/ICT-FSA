"""Mock-transport tests only: these do not exercise RTL, PCIe or an FPGA."""
import json
import unittest
from device_metrics import *

BASE = 0x9000
PROVENANCE = {'clock_source': 'test fixture only', 'source_commit': 'mock', 'bitstream_sha256': 'mock'}


def fixture():
    values = [0] * COUNTER_COUNT
    values[0:6] = [100, 80, 20, 2, 2, 0]
    values[9], values[14] = 8, 2
    values[24:28] = [48, 32, 64, 4]
    for i in range(4):
        values[28 + i * 7] = 70
        values[29 + i * 7] = 10
        values[31 + i * 7] = 20
        values[56 + i] = 30
    values[60:72] = [2, 90, 20, 30, 60, 80, 25, 91, 10, 20, 1000, 1101]
    return values


class Transport:
    observable_write_response = False

    def __init__(self):
        self.regs = {SA_CAP: SA_CAPABILITY, SA_ABI: 1, SA_STATUS: 0,
                     CAP: CAPABILITY, ABI: 1, COUNT: COUNTER_COUNT, EPOCH: 0,
                     STATUS: 0, INDEX: 0}
        self.values = fixture()
        self.writes = []
        self.ignore_command = None
        self.ignore_index = False
        self.change_on_index = None
        self.changed = False
        self.fail_stop = False
        self.stop_flags = 0
        self.now = 0

    def read32(self, address):
        offset = address - BASE
        if offset in (VALUE_LO, VALUE_HI):
            index = self.regs[INDEX]
            if self.change_on_index == index and not self.changed:
                self.regs[EPOCH] += 1
                self.changed = True
            value = self.values[index]
            return (value >> (32 if offset == VALUE_HI else 0)) & 0xffffffff
        return self.regs.get(offset, 0)

    def write32(self, address, value):
        offset = address - BASE
        self.writes.append((offset, value))
        if offset == COMMAND:
            if value == self.ignore_command:
                return
            if value == START:
                self.regs[EPOCH] = (self.regs[EPOCH] + 1) & 0xffffffff
                self.regs[STATUS] = RUNNING | (OVERFLOW if self.regs[EPOCH] == 0 else 0)
            else:
                if self.fail_stop:
                    raise OSError('injected STOP failure')
                flags = PARTIAL if self.regs[SA_STATUS] & 0x9 else 0
                self.regs[STATUS] = SNAPSHOT_VALID | self.stop_flags | flags | (self.regs[STATUS] & OVERFLOW)
        elif offset == INDEX:
            if not self.ignore_index:
                self.regs[INDEX] = value
        else:
            raise AssertionError(f'unexpected functional write: {offset:#x}')

    def clock(self):
        self.now += 0.000001
        return self.now

    def client(self):
        return DeviceMetrics(self, base=BASE, clock_hz=150_000_000,
                             provenance=PROVENANCE, clock=self.clock)


class Tests(unittest.TestCase):
    def test_probe_is_read_only_and_old_image_fails_without_writes(self):
        t = Transport()
        c = t.client()
        self.assertEqual(t.writes, [])
        for reg in (SA_CAP, SA_ABI, CAP, ABI, COUNT):
            old = t.regs[reg]
            t.regs[reg] = 0
            with self.assertRaisesRegex(UnsupportedMetrics, 'no writes issued'):
                t.client()
            self.assertEqual(t.writes, [])
            t.regs[reg] = old
        self.assertIsNone(c.epoch)

    def test_no_io_for_invalid_clock_or_provenance(self):
        t = Transport()
        for hz in (0, -1, True, float('inf'), float('nan'), '150 MHz'):
            with self.assertRaises(ValueError):
                DeviceMetrics(t, base=BASE, clock_hz=hz, provenance=PROVENANCE)
        for prov in ({}, {'clock_source': ''}, {'clock_source': 12}, None):
            with self.assertRaises(ValueError):
                DeviceMetrics(t, base=BASE, clock_hz=150e6, provenance=prov)
        for base in (-1, True, 3):
            with self.assertRaises(ValueError):
                DeviceMetrics(t, base=base, clock_hz=150e6, provenance=PROVENANCE)
        self.assertEqual(t.writes, [])

    def test_work_window_derived_metrics_and_units(self):
        t = Transport()
        c = t.client()
        with c.measure() as m:
            # Two descriptors fit in one window; client never submits or ACKs.
            pass
        report = m.report
        self.assertTrue(report['status']['valid_complete_window'])
        self.assertEqual(report['status']['invalid_reasons'], [])
        self.assertEqual(report['raw_values'], fixture())
        derived = report['derived']
        self.assertAlmostEqual(derived['elapsed_seconds'], 100 / 150e6)
        self.assertEqual(derived['descriptor_envelope_cycles'], 88)
        self.assertEqual(derived['axi_total_payload_bytes'], 320)
        self.assertEqual(derived['pv_useful_lane_fraction'], 0.5)
        self.assertAlmostEqual(derived['partial_pv_flops_per_observed_axi_byte'], .2)
        self.assertEqual(report['stages']['pv']['class_fraction_of_window']['feedback_wait'], .2)
        self.assertIn('not hardware idle', report['semantics']['feedback'])
        self.assertIn('No global bubble', report['semantics']['bubble'])
        self.assertEqual(set(report['host_timing_seconds']),
                         {'start_seconds', 'stop_seconds', 'snapshot_read_seconds', 'workload_wall_seconds'})
        self.assertTrue(all(v >= 0 for v in report['host_timing_seconds'].values()))
        self.assertEqual([w for w in t.writes if w[0] == COMMAND], [(COMMAND, START), (COMMAND, STOP)])
        self.assertTrue(all(reg in (COMMAND, INDEX) for reg, _ in t.writes))
        json.dumps(report, allow_nan=False)

    def test_busy_pending_done_error_prevent_start_without_ack(self):
        for state in (1, 2, 4, 8, 16):
            t = Transport()
            c = t.client()
            t.regs[SA_STATUS] = state
            with self.assertRaisesRegex(MetricsProtocolError, 'clean/idle'):
                c.start()
            self.assertEqual(t.writes, [])
        t = Transport()
        c = t.client()
        t.regs[STATUS] = RUNNING
        with self.assertRaisesRegex(MetricsProtocolError, 'already running'):
            c.start()
        self.assertFalse(t.writes)

    def test_ignored_start_and_stop_detected_without_retry(self):
        for command in (START, STOP):
            t = Transport()
            c = t.client()
            t.ignore_command = command
            if command == STOP:
                c.start()
            with self.assertRaisesRegex(MetricsProtocolError, 'readback mismatch'):
                c.start() if command == START else c.stop()
            self.assertTrue(c.poisoned)
            before = list(t.writes)
            with self.assertRaises(MetricsProtocolError):
                c.start()
            self.assertEqual(t.writes, before)
            self.assertEqual(t.regs[STATUS], 0 if command == START else RUNNING)

    def test_ignored_index_and_torn_snapshot(self):
        for problem in ('index', 'epoch'):
            t = Transport()
            c = t.client()
            c.start()
            c.stop()
            if problem == 'index':
                t.ignore_index = True
            else:
                t.change_on_index = 34
            with self.assertRaisesRegex(MetricsProtocolError, 'index write|torn bank'):
                c.snapshot()
            self.assertTrue(c.poisoned)
            self.assertEqual([x for x in t.writes if x[0] == COMMAND],
                             [(COMMAND, START), (COMMAND, STOP)])

    def test_epoch_change_before_stop_does_not_stop_other_owner(self):
        t = Transport()
        c = t.client()
        c.start()
        t.regs[EPOCH] += 1
        with self.assertRaisesRegex(MetricsProtocolError, 'another owner'):
            c.stop()
        self.assertEqual(t.writes, [(COMMAND, START)])

    def test_partial_fault_overflow_retained_with_invalid_reasons(self):
        t = Transport()
        c = t.client()
        c.start()
        t.regs[SA_STATUS] = 1
        t.stop_flags = FAULT_SEEN | OVERFLOW
        c.stop()
        report = c.snapshot()
        self.assertFalse(report['status']['valid_complete_window'])
        self.assertFalse(report['derived']['interpretation_valid'])
        self.assertEqual(report['status']['invalid_reasons'],
                         ['counter_overflow', 'fault_seen', 'hardware_partial'])
        self.assertEqual(report['raw_values'], fixture())
        self.assertEqual(t.regs[SA_STATUS], 1)  # STOP did not cancel the workload.

    def test_workload_exception_rethrown_with_partial_snapshot(self):
        t = Transport()
        c = t.client()
        original = TimeoutError('work still outstanding')
        with self.assertRaises(TimeoutError) as caught:
            with c.measure() as m:
                t.regs[SA_STATUS] = 1
                raise original
        self.assertIs(caught.exception, original)
        self.assertIn('workload_exception', m.report['status']['invalid_reasons'])
        self.assertIn('hardware_partial', m.report['status']['invalid_reasons'])
        self.assertIsNone(m.capture_error)
        self.assertEqual(t.regs[SA_STATUS], 1)

    def test_capture_failure_does_not_replace_workload_exception(self):
        t = Transport()
        c = t.client()
        t.fail_stop = True
        original = ValueError('workload failed')
        with self.assertRaises(ValueError) as caught:
            with c.measure() as m:
                raise original
        self.assertIs(caught.exception, original)
        self.assertIsNone(m.report)
        self.assertIn('injected STOP failure', m.capture_error)
        self.assertTrue(c.started)
        self.assertTrue(c.poisoned)
        self.assertEqual(t.regs[STATUS], RUNNING)
        self.assertEqual(t.writes, [(COMMAND, START), (COMMAND, STOP)])

    def test_capture_failure_on_normal_exit_propagates(self):
        t = Transport()
        c = t.client()
        t.fail_stop = True
        with self.assertRaisesRegex(OSError, 'STOP failure'):
            with c.measure() as m:
                pass
        self.assertIsNotNone(m.capture_error)

    def test_64bit_split_and_absent_event_decoding(self):
        t = Transport()
        c = t.client()
        t.values[8] = (1 << 40) + 123
        t.values[62] = UINT64_MAX
        c.start()
        c.stop()
        report = c.snapshot()
        self.assertEqual(report['raw']['ar_fires'], (1 << 40) + 123)
        self.assertIsNone(report['event_ticks']['first_score_tick'])
        self.assertEqual(report['raw']['first_score_tick'], UINT64_MAX)
        self.assertTrue(report['status']['valid_complete_window'])

    def test_conservation_bounds_and_lane_checks(self):
        for index, value, reason in ((2, 21, 'busy_idle_conservation_failed'),
                                     (28, 71, 'finalize_class_conservation_failed'),
                                     (25, 65, 'pv_lane_accounting_failed'),
                                     (27, 5, 'pv_lane_accounting_failed'),
                                     (60, 0, 'first_descriptor_tick_outside_window'),
                                     (61, 101, 'last_done_tick_outside_window'),
                                     (71, 1102, 'global_tick_window_mismatch'),
                                     (56, 101, 'finalize_arithmetic_count_exceeds_window'),
                                     (4, 1, 'descriptor_completion_count_mismatch')):
            values = fixture()
            values[index] = value
            report = make_report(values, status=SNAPSHOT_VALID, epoch=1,
                                 clock_hz=150e6, provenance=PROVENANCE)
            self.assertIn(reason, report['status']['invalid_reasons'])
            self.assertFalse(report['derived']['interpretation_valid'])

    def test_epoch_wrap_is_reported_as_overflow(self):
        t = Transport()
        c = t.client()
        t.regs[EPOCH] = 0xffffffff
        with c.measure() as m:
            pass
        self.assertEqual(m.report['window']['epoch'], 0)
        self.assertIn('counter_overflow', m.report['status']['invalid_reasons'])

    def test_successive_epochs_and_no_running_bank_reads(self):
        t = Transport()
        c = t.client()
        with self.assertRaises(MetricsProtocolError):
            c.snapshot()
        c.start()
        with self.assertRaises(MetricsProtocolError):
            c.snapshot()
        c.stop()
        first = c.snapshot()
        c.start()
        c.stop()
        second = c.snapshot()
        self.assertEqual(first['window']['epoch'], 1)
        self.assertEqual(second['window']['epoch'], 2)
        self.assertEqual(first['raw_values'], second['raw_values'])


if __name__ == '__main__':
    unittest.main()
