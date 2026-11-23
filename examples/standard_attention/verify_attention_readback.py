"""Decode simulated attention writeback and compare its independent arithmetic oracle.

This consumes a completed Verilator fixture, not a board capture or model result.
The producer test must check all write acknowledgements and export only a success.
"""
import argparse
from pathlib import Path
import torch
from output_layout import unpack_output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture_directory', type=Path)
    parser.add_argument('--value-dim', type=int, choices=(16, 64, 128), default=16)
    args = parser.parse_args()
    path = args.capture_directory
    actual = unpack_output((path / 'attention-output.bin').read_bytes(), args.value_dim, completed=True)
    expected = unpack_output((path / 'attention-expected.bin').read_bytes(), args.value_dim, completed=True)
    # Match the pre-existing C++ PWL + NR oracle limit, not a post-hoc threshold.
    scaled = (actual.double() - expected.double()).abs() / expected.double().abs().clamp_min(1)
    if not torch.all(scaled <= 5e-7):
        raise SystemExit(f'FAIL: normalized readback error {scaled.max().item():.9g} exceeds 5e-7')
    print(f'PASS: actual attention AXI memory -> Python [query,feature], '
          f'{actual.numel()} FP32 values; max mixed oracle error={scaled.max().item():.9g}')


if __name__ == '__main__':
    main()
