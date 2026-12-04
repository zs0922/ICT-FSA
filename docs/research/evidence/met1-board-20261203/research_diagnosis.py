"""Recompute the accounting decomposition; does not access hardware."""
import json
from pathlib import Path

rows = [json.loads(line) for line in (Path(__file__).parent / 'native-requests.jsonl').read_text().splitlines()]
result = {}
for case in dict.fromkeys(row['provenance']['case'] for row in rows):
    samples = [row for row in rows if row['phase'] == 'measured' and row['provenance']['case'] == case]
    assert len(samples) == 10
    assert all(row['numerical_pass'] and row['device_metrics']['status']['valid_complete_window'] for row in samples)
    def total(name):
        return sum(row['device_metrics']['raw'][name] for row in samples)
    w, b, a, i, m = (total(key) for key in ('elapsed_cycles', 'core_busy_cycles', 'pv_arith_active_cycles', 'pv_mac_issues', 'pv_useful_mac_lanes'))
    assert total('pv_mac_slots') == 16 * i
    factors = [b/w, a/b, i/a, m/(16*i)]
    import math
    assert math.isclose(math.prod(factors), m/(16*w), rel_tol=1e-12)
    result[case] = dict(samples=len(samples), ratios_from_summed_counters=dict(core_busy_over_window=factors[0], pv_arithmetic_over_core_busy=factors[1], pv_matrix_issues_over_pv_arithmetic=factors[2], useful_lanes_over_issued_slots=factors[3]), pv_matrix_useful_mac_over_16_per_cycle_reference=m/(16*w), pv_backpressure_over_core_busy=total('pv_output_backpressure_cycles')/b, warning='PV matrix-only accounting, not QK PE or whole-device utilization; factors are not independent speedups.')
print(json.dumps(result, indent=2))
