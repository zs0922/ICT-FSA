"""Check the standalone writer's actual AXI W capture, not attention numerics."""
import argparse
from pathlib import Path
import torch
from output_layout import unpack_output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    args = parser.parse_args()
    # This fixture is emitted only by the writer test after its successful run.
    result = unpack_output(args.capture.read_bytes(), 16, completed=True)
    expected = torch.arange(16, dtype=torch.float32)[:, None] * 1000 + torch.arange(16, dtype=torch.float32)
    torch.testing.assert_close(result, expected, rtol=0, atol=0)
    print('PASS: actual AXI W capture -> Python [query,feature], 256 exact FP32 values')


if __name__ == '__main__':
    main()
