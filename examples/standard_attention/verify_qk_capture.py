"""Check actual scratchpad-write bytes from the standalone QK loader fixture."""
import argparse
from pathlib import Path
import torch
from qk_layout import pack_qk


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    args = parser.parse_args()
    q = torch.arange(256, dtype=torch.int32).reshape(16, 16).to(torch.float16)
    k = (-torch.arange(256, dtype=torch.int32)).reshape(16, 16).to(torch.float16)
    expected = pack_qk(q, k).payload
    actual = args.capture.read_bytes()
    if actual != expected:
        raise SystemExit('FAIL: actual QK scratchpad bytes differ from host layout')
    print('PASS: actual QK scratchpad writes match host packing, 32 rows / 512 FP16 values')


if __name__ == '__main__':
    main()
