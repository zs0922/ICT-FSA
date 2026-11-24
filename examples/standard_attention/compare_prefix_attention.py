"""Read-only full-grid/prefix board comparison; never opens hardware."""
import argparse
import json
from pathlib import Path
import torch
from run_board_attention import check_result, digest


def compare(full, prefix):
    full, prefix = Path(full), Path(prefix)
    datasets = []
    for root, mode in ((full, False), (prefix, True)):
        provenance = json.loads((root/'provenance.json').read_text())
        summary = json.loads((root/'summary.json').read_text())
        if provenance.get('dry_run') or provenance.get('causal_prefix') is not mode:
            raise ValueError('wrong mode or dry-run evidence')
        if summary.get('status') != 'attention_smoke_pass' or summary.get('cases') != 8:
            raise ValueError('incomplete attention gate')
        if digest(root/'inputs.pt') != provenance['inputs_sha256']:
            raise ValueError('input artifact hash mismatch')
        inputs = torch.load(root/'inputs.pt', weights_only=True)
        outputs = torch.load(root/'outputs.pt', weights_only=True)
        records = json.loads((root/'cases.json').read_text())
        names = [c['name'] for c in inputs]
        if len(names) != 8 or len(set(names)) != 8 or set(outputs) != set(names):
            raise ValueError('missing/duplicate cases')
        if [r['name'] for r in records] != names:
            raise ValueError('case ordering/identity mismatch')
        for c, r in zip(inputs, records):
            _, passed = check_result(c, outputs[c['name']], r['trace'], causal_prefix=mode)
            if not passed:
                raise ValueError('independent numerical gate failed')
        datasets.append((provenance, inputs, outputs, records))
    a, b = datasets
    for key in ('bitstream_sha256_operator_confirmed','device','bdf','workspace','source_hashes','mmio_sha256'):
        if a[0][key] != b[0][key]:
            raise ValueError('unmatched provenance: '+key)
    rows = []
    for ca, cb, ra, rb in zip(a[1], b[1], a[3], b[3]):
        for key in ('name','query_start','causal'):
            if ca[key] != cb[key]:
                raise ValueError('unmatched input '+key)
        for key in ('q','k','v'):
            if ca[key].dtype != cb[key].dtype or not torch.equal(ca[key], cb[key]):
                raise ValueError('unmatched tensor '+key)
        x, y = a[2][ca['name']], b[2][ca['name']]
        # Require exact finite outputs for this deterministic fixed-board gate.
        if not torch.equal(x, y):
            raise ValueError('full/prefix output differs: '+ca['name'])
        rows.append(dict(name=ca['name'], full_tiles=ra['trace']['completed_tiles'],
                         prefix_tiles=rb['trace']['completed_tiles'], outputs_equal=True))
    return dict(status='paired_attention_pass', cases=rows, performance_acceptance=False,
                scope='same-source explicit schedule comparison; not pretrained-model acceptance')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--full', type=Path, required=True)
    p.add_argument('--prefix', type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(compare(a.full, a.prefix), indent=2))


if __name__ == '__main__':
    main()
