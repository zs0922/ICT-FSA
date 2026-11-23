# SA01 host tile scheduler

`examples/standard_attention/backend.py` connects the existing descriptor port,
Q/K and V layouts, and acknowledged output decoder. It schedules one head with
multiple 16-row Q blocks and 16-key tiles, reusing three explicit 8KiB slots only
after successful tile completion. There is no global allocator. The caller must
exclusively own both device and workspace for the whole backend lifetime.

Inputs are CPU FP16 Q/K and CPU FP32 V; no conversion is implicit. Supported
head/value dimensions are 16/64/128. Query positions are explicit absolute
positions; KV begins at zero. Causal and noncausal modes are explicit. Callers
must crop invalid KV padding; arbitrary additive masks are not accepted. Empty
KV is sent as a zero tile and is not silently computed on CPU.

All input tiles are packed and checked before the first upload. This intentionally
uses host memory proportional to the tile schedule, including repeated Q packing;
it is a correctness baseline, not the final cache/streaming optimization. Device
allocation reuse is bounded to 24KiB in the accepted 256MiB physical aperture.

The transport is supplied explicitly and must implement ordered `read32`,
`write32`, `upload`, and `download`. This checkpoint uses software protocol
emulation, **not a production XDMA adapter**. In particular the current MMIO
contract requires observable write errors, which must not be silently assumed
from an mmap access. SA01 capability checking is retained. No hardware was
accessed or programmed and no model ran.

The scheduler records packing, upload, submit, wait, download and total time,
bytes and submitted/completed tile counts. The execution label is taken from the
transport, defaulting to unverified; it is provenance metadata, not hardware
attestation. It never reports a numerical count as confirmed FPGA participation.
A failure poisons the backend, and timeout does not cancel DMA or authorize
workspace reuse. Concurrent calls are rejected. Recovery requires external
coordinated quiescence/reset, not merely constructing another Python object.

## Validation

```bash
"$FSA_CONST_PYTHON" examples/standard_attention/test_backend.py
"$FSA_CONST_PYTHON" -m unittest discover -s examples/standard_attention -p 'test_*.py'
```

Six scheduler tests pass: causal/noncausal d16/d64/d128, prefill33, decode1/KV65,
chunk17/KV65, empty KV, tails, repeated calls, invalid late tile before I/O,
DMA failure, short readback, concurrent ownership and workspace admission.
Numerical comparison uses Torch SDPA with explicit masks and the exact quantized
inputs. The emulator computes true-exp attention; this proves host layout and
scheduling behavior, not the hardware PWL arithmetic. Existing separate RTL
numerical evidence remains necessary. All 39 standard-attention software tests
pass. Logs and source hashes are archived under `evidence/host-scheduler/`.

Next: grouped-head/batch and model cache scheduling, production transport with
explicit error/ownership semantics, then identical workloads against the new
standard-attention image. The old d16 A150/IFETCH image cannot run this protocol.

## Long schedule regression

`check_long_schedule.py` additionally exercises d64 with KV1024 on the same
backend/workspace: prefill1024 (4,096 tiles), decode1 at position1023 (64 tiles),
and chunk17 at position1007 (128 tiles). All submitted tiles complete and output
matches masked Torch SDPA; max absolute errors are respectively 7.45058e-8,
4.47035e-8 and 1.49012e-8. Inputs are bounded synthetic normal values. Evidence
is in `evidence/long-schedule/`. This uses the true-exp CPU emulator, not the RTL
or FPGA. The recorded wall times must not be reported as accelerator times.

```bash
"$FSA_CONST_PYTHON" examples/standard_attention/check_long_schedule.py
```
