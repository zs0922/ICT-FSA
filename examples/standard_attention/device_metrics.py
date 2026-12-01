"""Opt-in SA01 MET1 observer client; no device, clock, reset or fallback assumed.

Use one exclusive owner and ordered read32/write32 operations. A measurement may
cover many descriptors. Counter reads happen only after STOP freezes the bank.
The reported interval includes host gaps inside START/STOP; it is not pure
arithmetic time. This client cannot identify a loaded image from a file hash.
"""
from collections.abc import Mapping
import copy
import json
import math
import time

SA_CAP, SA_ABI, SA_STATUS = 0x00, 0x04, 0x08
SA_CAPABILITY = 0x53413031
CAP, ABI, STATUS, COMMAND = 0x20, 0x24, 0x28, 0x2c
INDEX, VALUE_LO, VALUE_HI, COUNT, EPOCH = 0x30, 0x34, 0x38, 0x3c, 0x40
CAPABILITY, VERSION, COUNTER_COUNT = 0x4d455431, 1, 72
RUNNING, SNAPSHOT_VALID, OVERFLOW, FAULT_SEEN, PARTIAL = 1, 2, 4, 8, 16
KNOWN_STATUS = RUNNING | SNAPSHOT_VALID | OVERFLOW | FAULT_SEEN | PARTIAL
START, STOP = 1, 2
UINT64_MAX = (1 << 64) - 1
UNITS = ('finalize', 'softmax', 'pv', 'normalize')
CLASSES = ('idle', 'progress', 'input_wait', 'feedback_wait',
           'output_backpressure', 'control', 'fault')
NAMES = (
    'elapsed_cycles', 'core_busy_cycles', 'core_idle_cycles',
    'descriptor_fires', 'done_fires', 'error_cycles',
    'load_command_fires', 'dot_command_fires', 'ar_fires', 'r_beats',
    'ar_stall_cycles', 'r_gap_cycles', 'r_stall_cycles', 'aw_fires',
    'w_beats', 'b_fires', 'aw_stall_cycles', 'w_stall_cycles', 'b_gap_cycles',
    'score_beats', 'weight_beats', 'value_beats', 'numerator_beats',
    'output_beats', 'score_kept_lanes', 'pv_useful_mac_lanes',
    'pv_mac_slots', 'pv_mac_issues',
) + tuple(f'{unit}_{state}_cycles' for unit in UNITS for state in CLASSES) + tuple(
    f'{unit}_arith_active_cycles' for unit in UNITS
) + (
    'first_descriptor_tick', 'last_done_tick', 'first_score_tick',
    'first_weight_tick', 'first_numerator_tick', 'first_output_tick',
    'last_r_tick', 'last_b_tick', 'first_dot_tick', 'last_dot_tick',
    'start_global_tick', 'stop_global_tick',
)
assert len(NAMES) == COUNTER_COUNT


class UnsupportedMetrics(RuntimeError):
    """The current endpoint does not expose the required observer capability."""


class MetricsProtocolError(RuntimeError):
    """Observer state/transport is ambiguous; no automatic hardware recovery."""


def _provenance(clock_hz, provenance):
    if (isinstance(clock_hz, bool) or not isinstance(clock_hz, (int, float))
            or not math.isfinite(clock_hz) or clock_hz <= 0):
        raise ValueError('clock_hz must be an explicit finite positive DUT frequency')
    if (not isinstance(provenance, Mapping)
            or not isinstance(provenance.get('clock_source'), str)
            or not provenance['clock_source'].strip()):
        raise ValueError('provenance must include a nonempty clock_source; no assumed frequency')
    # Freeze caller metadata and reject values that cannot be preserved in JSON.
    return json.loads(json.dumps(dict(provenance), allow_nan=False))


def make_report(values, *, status, epoch, clock_hz, provenance, host_timing=None,
                workload_exception=None):
    """Describe a frozen bank, including invalid/partial data without hiding it.

    Pure formatter; this does not certify hardware, model accuracy or completion.
    """
    provenance = _provenance(clock_hz, provenance)
    if len(values) != COUNTER_COUNT or any(
            type(v) is not int or not 0 <= v <= UINT64_MAX for v in values):
        raise ValueError('expected exactly 72 uint64 register values')
    raw = dict(zip(NAMES, values))
    elapsed = values[0]
    reasons = []
    if status & RUNNING or not status & SNAPSHOT_VALID:
        reasons.append('bank_not_frozen')
    if status & ~KNOWN_STATUS:
        reasons.append('unknown_status_bits')
    for bit, name in ((OVERFLOW, 'counter_overflow'), (FAULT_SEEN, 'fault_seen'),
                      (PARTIAL, 'hardware_partial')):
        if status & bit:
            reasons.append(name)
    if workload_exception is not None:
        reasons.append('workload_exception')
    if values[1] + values[2] != elapsed:
        reasons.append('busy_idle_conservation_failed')
    if values[3] != values[4]:
        reasons.append('descriptor_completion_count_mismatch')
    if values[5]:
        reasons.append('endpoint_error_cycles_nonzero')
    stages = {}
    for unit_index, unit in enumerate(UNITS):
        counts = dict(zip(CLASSES, values[28 + unit_index * 7:35 + unit_index * 7]))
        if sum(counts.values()) != elapsed:
            reasons.append(f'{unit}_class_conservation_failed')
        arithmetic = values[56 + unit_index]
        if arithmetic > elapsed:
            reasons.append(f'{unit}_arithmetic_count_exceeds_window')
        if counts['fault']:
            reasons.append(f'{unit}_fault_cycles_nonzero')
        stages[unit] = {
            'class_cycles': counts,
            'class_fraction_of_window': {k: v / elapsed if elapsed else None
                                         for k, v in counts.items()},
            'arith_active_cycles': arithmetic,
            'arith_active_fraction_of_window': arithmetic / elapsed if elapsed else None,
        }
    if values[25] > values[26] or values[26] != values[27] * 16:
        reasons.append('pv_lane_accounting_failed')
    events = {}
    for index in range(60, 70):
        value = values[index]
        events[NAMES[index]] = None if value == UINT64_MAX else value
        if value != UINT64_MAX and not 1 <= value <= elapsed:
            reasons.append(f'{NAMES[index]}_outside_window')
    if values[71] < values[70] or values[71] - values[70] - 1 != elapsed:
        reasons.append('global_tick_window_mismatch')
    for first, last in ((60, 61), (68, 69)):
        if values[first] != UINT64_MAX and values[last] != UINT64_MAX and values[last] < values[first]:
            reasons.append(f'{NAMES[last]}_precedes_{NAMES[first]}')
    read_bytes, write_bytes = values[9] * 32, values[14] * 32
    payload = read_bytes + write_bytes
    envelope = (values[61] - values[60]
                if values[60] != UINT64_MAX and values[61] != UINT64_MAX
                and values[61] >= values[60] else None)
    valid = not reasons
    return {
        'schema': 'ict-fsa.device-metrics', 'schema_version': 1,
        'capability': {'magic': '0x4d455431', 'abi': VERSION, 'register_count': COUNTER_COUNT},
        'provenance': provenance,
        'timebase': {'clock_hz': clock_hz, 'clock_source': provenance['clock_source'],
                     'verified_by_client': False, 'cycle_unit': 'DUT clock cycle'},
        'window': {'epoch': epoch, 'start_global_tick': values[70], 'stop_global_tick': values[71],
                   'edges': 'START and STOP excluded; elapsed = stop - start - 1; global ticks saturate and overflow invalidates the window',
                   'relative_event_origin': 'START edge; first sampled edge is 1',
                   'includes': 'all DUT cycles and host gaps between accepted START/STOP'},
        'status': {'raw': status, 'snapshot_valid': bool(status & SNAPSHOT_VALID),
                   'running': bool(status & RUNNING), 'overflow': bool(status & OVERFLOW),
                   'fault_seen': bool(status & FAULT_SEEN), 'partial': bool(status & PARTIAL),
                   'valid_complete_window': valid, 'invalid_reasons': reasons,
                   'descriptors_observed': values[3], 'workload_exception': workload_exception},
        'raw_values': list(values), 'raw': raw,
        'units': {'cycle_counts': 'cycles', 'events': 'accepted handshakes',
                  'timestamps': 'cycles', 'timestamp_absent_raw': UINT64_MAX,
                  'axi_beat_payload': '32 bytes', 'pv_mac_lanes': 'useful scalar multiply-adds'},
        'event_ticks': events, 'stages': stages,
        'derived': {
            'interpretation_valid': valid,
            'elapsed_seconds': elapsed / clock_hz,
            'descriptor_envelope_cycles': envelope,
            'descriptor_envelope_seconds': envelope / clock_hz if envelope is not None else None,
            'axi_read_payload_bytes': read_bytes, 'axi_write_payload_bytes': write_bytes,
            'axi_total_payload_bytes': payload,
            'axi_payload_bytes_per_second': payload * clock_hz / elapsed if elapsed else None,
            'pv_useful_lane_fraction': values[25] / values[26] if values[26] else None,
            'pv_useful_flops': values[25] * 2,
            'partial_pv_flops_per_observed_axi_byte': values[25] * 2 / payload if payload else None,
        },
        'semantics': {
            'overlap': 'Units and AXI channels overlap. Do not sum stage times or waiting categories.',
            'feedback': 'Feedback wait can contain live arithmetic pipeline work; it is not hardware idle.',
            'bubble': 'No global bubble ratio is inferred from stage activity or lane utilization.',
            'traffic': 'Accepted SA01 memory-master AXI payload only; excludes host upload/download traffic on other masters, physical DDR/HBM commands and protocol overhead.',
            'arithmetic_intensity': 'Partial PV multiply-adds / observed AXI payload, not full attention arithmetic intensity.',
            'completion': 'A valid counter window is not numerical correctness, workload success, or board signoff.',
        },
        'host_timing_seconds': copy.deepcopy(host_timing or {}),
    }


class DeviceMetrics:
    """Optional single-owner observation control. Existing default execution is unchanged."""
    def __init__(self, transport, *, base, clock_hz, provenance, clock=time.perf_counter):
        if type(base) is not int or base < 0 or base % 256:
            raise ValueError('base must be an explicit nonnegative 256-byte-aligned page address')
        self.provenance = _provenance(clock_hz, provenance)
        self.transport, self.base, self.clock_hz, self.clock = transport, base, clock_hz, clock
        self.epoch, self.started, self.poisoned = None, False, False
        self.host_timing = {}
        try:
            identity = (self._read(SA_CAP), self._read(SA_ABI), self._read(CAP),
                        self._read(ABI), self._read(COUNT))
        except Exception as exc:
            raise UnsupportedMetrics('Cannot read SA01/MET1 capability; no writes issued, no fallback') from exc
        if identity != (SA_CAPABILITY, 1, CAPABILITY, VERSION, COUNTER_COUNT):
            raise UnsupportedMetrics(f'SA01/MET1 capability/version/count mismatch {identity}; no writes issued, no fallback')

    def _read(self, offset):
        value = self.transport.read32(self.base + offset)
        if type(value) is not int or not 0 <= value <= 0xffffffff:
            raise MetricsProtocolError('transport returned a non-uint32 register value')
        return value

    def _write(self, offset, value):
        self.transport.write32(self.base + offset, value)

    def start(self):
        if self.poisoned or self.started:
            raise MetricsProtocolError('metrics client faulted or already measuring; no command issued')
        begin = self.clock()
        if self._read(SA_STATUS) != 0:
            raise MetricsProtocolError('SA01 is not clean/idle; this client never resets, acknowledges or cancels it')
        status = self._read(STATUS)
        if status & RUNNING or status & ~KNOWN_STATUS:
            raise MetricsProtocolError('observer already running or status unsupported; no command issued')
        expected = (self._read(EPOCH) + 1) & 0xffffffff
        # From this write onward an I/O exception can leave measurement running.
        self.epoch, self.started = expected, True
        try:
            self._write(COMMAND, START)
            status, epoch = self._read(STATUS), self._read(EPOCH)
            if (status & ~OVERFLOW) != RUNNING or epoch != expected:
                raise MetricsProtocolError('START readback mismatch; command may be ignored or ownership changed')
        except BaseException:
            self.poisoned = True
            raise
        finally:
            self.host_timing = {'start_seconds': self.clock() - begin}
        return self

    def stop(self):
        if not self.started:
            raise MetricsProtocolError('this client has not started a measurement')
        begin = self.clock()
        try:
            if self._read(EPOCH) != self.epoch or not self._read(STATUS) & RUNNING:
                raise MetricsProtocolError('measurement epoch/state changed; STOP not issued to another owner')
            self._write(COMMAND, STOP)
            status, epoch = self._read(STATUS), self._read(EPOCH)
            if (epoch != self.epoch or status & RUNNING or not status & SNAPSHOT_VALID
                    or status & ~KNOWN_STATUS):
                raise MetricsProtocolError('STOP readback mismatch; bank may still be running')
            self.started = False
        except BaseException:
            self.poisoned = True
            raise
        finally:
            self.host_timing['stop_seconds'] = self.clock() - begin

    def snapshot(self, *, workload_exception=None):
        """Read frozen values; index writes cannot affect attention control/data."""
        begin = self.clock()
        if self.epoch is None or self.started:
            raise MetricsProtocolError('a completed STOP owned by this client is required before reading values')
        try:
            status, epoch = self._read(STATUS), self._read(EPOCH)
            if (epoch != self.epoch or status & RUNNING or not status & SNAPSHOT_VALID
                    or status & ~KNOWN_STATUS):
                raise MetricsProtocolError('snapshot is not frozen or epoch/ABI changed')
            values = []
            for index in range(COUNTER_COUNT):
                self._write(INDEX, index)
                if self._read(INDEX) != index:
                    raise MetricsProtocolError('counter index write ignored/readback mismatch')
                lo, hi = self._read(VALUE_LO), self._read(VALUE_HI)
                values.append(lo | hi << 32)
            if self._read(STATUS) != status or self._read(EPOCH) != epoch:
                raise MetricsProtocolError('snapshot changed during read; discarded torn bank')
        except BaseException:
            self.poisoned = True
            raise
        finally:
            self.host_timing['snapshot_read_seconds'] = self.clock() - begin
        return make_report(values, status=status, epoch=epoch, clock_hz=self.clock_hz,
                           provenance=self.provenance, host_timing=self.host_timing,
                           workload_exception=workload_exception)

    def measure(self):
        """Context manager spanning caller work; .report/.capture_error retain results."""
        return Measurement(self)


class Measurement:
    def __init__(self, client):
        self.client, self.report, self.capture_error = client, None, None
        self._begin = None

    def __enter__(self):
        self.client.start()
        self._begin = self.client.clock()
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.client.host_timing['workload_wall_seconds'] = self.client.clock() - self._begin
        description = None if exc is None else f'{exc_type.__name__}: {exc}'
        try:
            self.client.stop()
            self.report = self.client.snapshot(workload_exception=description)
        except BaseException as capture_error:
            self.capture_error = f'{type(capture_error).__name__}: {capture_error}'
            if exc is None:
                raise
            # Preserve the workload's original exception even if STOP/read also fail.
            if hasattr(exc, 'add_note'):
                exc.add_note('Device metrics capture also failed: ' + self.capture_error)
        return False
