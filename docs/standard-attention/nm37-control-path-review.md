# Generated NM37 control-path regression

## Defect and fix

The initial `ecd20e18` elaboration checkpoint did not prove a usable control write path. `AXI4Fragmenter` requires its `AXI4FragLast` response echo. `AXI4StandardAttention` initializes the Diplomacy B response to zero and maps the scalar core's ID/RESP, but cannot return the Fragmenter echo. Consequently the Fragmenter discarded every B response. Generated RTL tied `core.s_b_ready` high, discarded `core.s_b_resp`, and removed the adapter's control B ports. A host could send a command but never receive its write acknowledgement.

The standard configuration now connects XDMA Lite through `AXI4Buffer` directly to the adapter. XDMA Lite supplies single-word requests; fragmentation is unnecessary. The legacy branch is unchanged. Future full-AXI burst masters must not be substituted without a new contract and verification.

The structural audit now rejects the old generated output due to missing control B ports. The fixed generation retains B READY/VALID/RESP. This is a necessary structural check, not by itself a protocol proof.

## Runtime test scope

`run_nm37_control_path.sh` first checks the actual NM37 elaboration, then wraps its generated `AXI4Buffer` and `AXI4StandardAttention` with the packaged real attention core. Memory inputs are stalled and no compute command is submitted. Tests exercise SA01 discovery, descriptor-shadow writes/readback, both AW/W arrival orders, B/R response stalls, high-address alias rejection and rejection of the old 0x8000 page.

The wrapper connects ports by their generated names and rejects missing expected control connections. It does not instantiate XDMA vendor clock converters, the HBM crossbar or a DDR/HBM model. This is a control-path runtime regression, not full-board simulation, numerical revalidation or a timing result.

An initial test attempt mistakenly wrote submitted-job register 0x9010, which is read-only and correctly returned SLVERR. The test was corrected to use writable descriptor shadow word 0x90cc. Failed attempt `/tmp/fsa-nm37-control-path.iP0lv2` is retained; no hardware behavior was changed to accommodate the test mistake.

## Accepted result

Fresh baseline/legacy/standard elaboration and strengthened structural checks passed. Generated Buffer + adapter runtime passed **22 writes and 24 reads**, including response backpressure and rejected high-address aliases. Source pre/post hashes passed. See [evidence manifest](evidence/nm37-control-path-checkpoint/manifest.json). This does not imply shared-memory or board acceptance.

## Reproduce

After fresh elaboration using the commands in `prototypes/standard_attention/NM37_INTEGRATION.md`:

```bash
bash prototypes/standard_attention/run_nm37_control_path.sh "$ELAB_RESULT"
```

See the evidence manifest for final accepted paths and hashes. Full shared-memory contention/reset tests, physical implementation, board testing and real pretrained-model integration remain outstanding. No bitstream was produced or programmed.
