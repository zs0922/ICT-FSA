#!/usr/bin/env python3
"""Freeze the long-lived Bash driver in memory before starting implementation."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile


def run_frozen(script, elaboration, root, evidence):
    body = script.read_text()
    (evidence / 'driver.sh').write_text(body)
    (evidence / 'launch.json').write_text(json.dumps({
        'driver': str(script), 'root': str(root), 'elaboration': str(elaboration),
        'sha256': hashlib.sha256(body.encode()).hexdigest(),
        'method': 'bash -c frozen_body original_script_path elaboration',
    }, indent=2) + '\n')
    # Keep $0 as the original pathname so the driver's dirname-based ROOT is
    # unchanged. Bash reads the immutable command argument, not the live file
    # after returning from the hours-long Vivado child.
    result = subprocess.run(['bash', '-c', body, str(script), str(elaboration)], cwd=root)
    (evidence / 'exit-code.txt').write_text(str(result.returncode) + '\n')
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('elaboration', type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    elaboration = args.elaboration.resolve(strict=True)
    if not elaboration.is_dir():
        parser.error('elaboration must be a directory')
    evidence = Path(tempfile.mkdtemp(prefix='fsa-frozen-implementation-launch.'))
    print('Frozen driver evidence: ' + str(evidence), flush=True)
    return run_frozen(root / 'prototypes/standard_attention/run_nm37_implementation.sh',
                      elaboration, root, evidence)


if __name__ == '__main__':
    raise SystemExit(main())
