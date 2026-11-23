# Experimental SA01 XDMA transport

`examples/standard_attention/xdma_transport.py` supplies persistent user MMIO and
DMA file handles to the standard backend. Constructor inputs are explicit:
`device=xdmaN`, canonical BDF, the checked-out `xdma_mmio.py` path and owned
workspace range. All three sysfs device mappings and character nodes are checked.
The user handle is advisory-locked; this does not exclude old tools ignoring
flock, so operator-established exclusive access is still required.

MMIO uses the existing raw-C single-store implementation, not Python mmap writes.
The allowed control page is SA01 at 0x9000; only descriptor shadow and command
writes are admitted. DMA offsets are explicit, 32-byte aligned, inside the owned
256MiB aperture. File handles are reused; there is no debug dumping or automatic
retry. A short DMA read/write or I/O exception poisons the transport. Closing
handles does not cancel a task or release/reassign the device memory reservation.

## mmap error visibility

The transport declares `observable_write_response=False`. DescriptorPort reads
each shadow word back before START and checks both submitted job ID and visible
endpoint state after START. ACK already requires clean idle state afterward.
This detects dropped descriptor stores or a rejected START with a stale job ID.
It does not expose every AXI SLVERR, guarantee PCIe fault recovery, or substitute
for physical ordering/driver validation. SIGBUS or a stuck device read may not
be catchable as a Python exception. Use an external process timeout on board.
A terminated process does not prove the device is quiescent.

Its execution label is `xdma-sa01-unverified-image`: neither path mapping nor a
bit file hash identifies what is actually loaded. Operator programming and SA01
capability checks remain necessary. This checkpoint did **not** access hardware.

## Checks performed

Seven new tests use ordinary temporary files or the software protocol emulator:
explicit DMA offsets, persistent handles, idempotent close, short read/write
poisoning without retry, workspace bounds, dropped shadow write before START,
successful readback path and rejected START with stale ID. No test bypass is
available in the production constructor. Constructor sysfs/device checks and
real driver ordering are not established by these tests.

All 51 standard-attention software tests pass. Evidence:
`evidence/xdma-transport/`. No FPGA numerical or performance claim follows.

```bash
"$FSA_CONST_PYTHON" examples/standard_attention/test_xdma_transport.py
"$FSA_CONST_PYTHON" -m unittest discover -s examples/standard_attention -p 'test_*.py'
```

After a new SA01 image has passed physical review and been programmed by the
operator, the transport can be passed into AttentionBackend. Do not run it against
the historical A150 IFETCH bitstream. The board smoke-test CLI and recorded image
provenance will be added before board acceptance; this is not yet a board runbook.
