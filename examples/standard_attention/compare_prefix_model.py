"""Read-only paired causal-prefix model trajectory gate; no performance claim."""
import argparse
import json
import math
from pathlib import Path
import torch
from compare_baseline_matrix import MATCH_FIELDS
from plan_context_extension import REVISIONS, budget
from run_context_extension import review_case


def prefix_budget(length, outputs, heads):
    if any(type(v) is not int or v <= 0 for v in (length, outputs, heads)):
        raise ValueError('positive integer workload sizes required')
    result = budget(length, outputs, heads)
    blocks = math.ceil(length/16)
    tiles = 28*heads*(blocks*(blocks+1)//2 + sum(math.ceil((length+i)/16) for i in range(1,outputs)))
    result.update(tiles=tiles, upload_bytes=tiles*16384,
                  note='per FPGA trajectory, causal-prefix d128 prefill plus cached decode; not KV-cache allocation')
    return result


def compare(full, prefix):
    roots = [Path(full), Path(prefix)]
    prov = [json.loads((r/'provenance.json').read_text()) for r in roots]
    summaries = [json.loads((r/'summary.json').read_text()) for r in roots]
    for p, mode in zip(prov, (False, True)):
        if p.get('causal_prefix') is not mode or p.get('dry_run') is not False:
            raise ValueError('wrong explicit schedule or dry-run evidence')
    for field in (*MATCH_FIELDS, 'source_hashes'):
        if field not in prov[0] or prov[0][field] != prov[1].get(field):
            raise ValueError('unmatched provenance: '+field)
    model = prov[0]['model']
    if model not in REVISIONS or prov[0]['revision'] != REVISIONS[model][0]:
        raise ValueError('unsupported model/revision')
    ids = summaries[0]['prompt_token_ids']
    if len(ids) != 1 or not ids[0] or summaries[1]['prompt_token_ids'] != ids:
        raise ValueError('prompt tokens mismatch/empty')
    outputs = len(summaries[0]['native_ids'])
    if outputs < 1:
        raise ValueError('empty generation')
    length = len(ids[0]); heads = REVISIONS[model][1]
    reviews = []
    for index, root in enumerate(roots):
        traffic = prefix_budget(length,outputs,heads) if index else budget(length,outputs,heads)
        entry = dict(out=str(root),model=model,prompt=prov[0]['prompt'],input_tokens=length,
                     output_tokens=outputs,prompt_token_ids=ids[0],per_trajectory_budget=traffic)
        reviews.append(review_case(entry))
    tensors = [torch.load(r/'logits.pt', weights_only=True, map_location='cpu') for r in roots]
    for kind in ('native','teacher_forced','free'):
        if summaries[0][kind+'_ids'] != summaries[1][kind+'_ids']:
            raise ValueError('cross-schedule token divergence: '+kind)
        for a,b in zip(tensors[0][kind],tensors[1][kind]):
            if not torch.equal(a,b):
                raise ValueError('cross-schedule logits differ: '+kind+'; retain for numerical review')
    return dict(status='paired_model_trajectory_pass', model=model, input_tokens=length,
                output_tokens=outputs, full_grid=reviews[0], causal_prefix=reviews[1],
                performance_acceptance=False,
                scope='equal saved full/prefix trajectories with schedule-specific traffic; not broad model quality')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--full', type=Path, required=True)
    p.add_argument('--prefix', type=Path, required=True)
    a=p.parse_args()
    print(json.dumps(compare(a.full,a.prefix),indent=2))


if __name__=='__main__':main()
