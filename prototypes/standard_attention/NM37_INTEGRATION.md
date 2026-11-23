# Experimental NM37 standard-attention integration

The explicit configuration is `chipyard.fpga.nm37.StandardAttentionNM37Config`.
`EmptyNM37Config` remains legacy and does not need an attention RTL package.
The two modes are elaboration-time alternatives; the new configuration replaces,
rather than adds beside, the legacy FSA array. It does not implement the legacy
instruction/MMIO ABI. Standard attention uses SA01 at control page 0x9000.

The standard control slave advertises the full 32-bit control address space so
XDMA does not truncate high bits before the verified page decoder. Only 0x9000
through 0x90ff is accepted by that decoder. This is a separate control fabric,
not a reservation of HBM address space. HBM allocation remains independently
limited to the first 256MiB by hardware descriptor checks.

## Generate and verify from current sources

These commands are an experimental cached-toolchain flow, not a clean-machine
installer or an accepted bitstream build. Use the existing Scala2.13.16/Chisel6.7
cache, firtool1.75 and Verilator environment described by the earlier prototypes.
Set the following to real local paths (the scripts' defaults are workstation-specific):

```bash
export FSA_TOOL_JAR=/absolute/path/to/bootstrap-dependencies-generator.jar
export FSA_MAVEN_CACHE=/absolute/path/to/coursier/maven2
export CHISEL_FIRTOOL_PATH=/absolute/path/to/firtool-bin
export FSA_CONST_PYTHON=/absolute/path/to/python-with-numpy-and-torch
export PACKAGE=/absolute/path/to/new-standard-attention-package
bash prototypes/standard_attention/package_attention.sh "$PACKAGE"
bash prototypes/standard_attention/run_packaged_attention.sh "$PACKAGE"
# Use the Results directory printed by the preceding command.
export SIM_RESULT=/tmp/fsa-packaged-attention.REPLACE
"$FSA_CONST_PYTHON" examples/standard_attention/verify_mmio_attention.py "$SIM_RESULT"
"$FSA_CONST_PYTHON" examples/standard_attention/verify_attention_readback.py "$SIM_RESULT"
bash prototypes/standard_attention/run_nm37_elaboration.sh "$PACKAGE"
# Use that runner's Results directory, not the simulation directory.
export ELAB_RESULT=/tmp/fsa-nm37-attention-elaboration.REPLACE
python3 prototypes/standard_attention/audit_nm37_elaboration.py "$ELAB_RESULT"
bash prototypes/standard_attention/run_nm37_control_path.sh "$ELAB_RESULT"
bash prototypes/standard_attention/run_nm37_xbar.sh "$ELAB_RESULT"
bash prototypes/standard_attention/run_nm37_response_ownership.sh "$ELAB_RESULT"
bash prototypes/standard_attention/run_nm37_memory_path.sh "$ELAB_RESULT"
bash prototypes/standard_attention/run_nm37_read_contention.sh "$ELAB_RESULT"
bash prototypes/standard_attention/run_nm37_rw_contention.sh "$ELAB_RESULT"
bash prototypes/standard_attention/run_nm37_full_path.sh "$ELAB_RESULT"
bash prototypes/standard_attention/run_generated_hbm_startup.sh "$ELAB_RESULT"
bash prototypes/standard_attention/run_nm37_startup_path.sh "$ELAB_RESULT"
```

Never reuse an existing package output path; the packager refuses it. The runner
recompiles current integration/FSA/EasyFloat/NM37/U280 classes before the dependency
JAR, checks class origins, and compares the default mode with the parent harness
and configuration at `0214d40b`. The historical Git object must be available.
All outputs go to new directories; old build/results are not rewritten.

The package is a single namespaced RTL file with a manifest and hashes, not an
arbitrary copied `/tmp` elaboration. Its generated-only carrier is removed; the
live top is `axi_control_attention`. Normal packaged regression uses this exact
single file without external RTL preprocessor defines. The BlackBox requires:

```text
-Dfsa.standardAttentionRTL=/absolute/path/to/verified-package
```

This property is needed only in standard mode; a missing or hash-mismatched file
fails elaboration. The source-level BlackBox wiring is checked against negotiated
address/data/ID widths. The generated `design.StandardAttentionConfig.json`
records the resulting interface and must not be replaced by legacy FSAConfig.json.

## What this does not yet accept

The elaboration runner requests a 150MHz DUT and APB100 clock topology, but does
not run Vivado synthesis/place-and-route. It does not export or program a bitstream.
The standard master connects to the existing HBM xbar alongside XDMA; actual
bounded contention/reordering/startup simulations now pass with generated components.
Complete vendor-IP integration and CDC/timing review remain required. The old
150MHz bitstream cannot run this standard interface.

Control-bridge requests/responses must be included in reset quiescence; the
exposed datapath busy alone is insufficient. Memory and bridge faults require
explicit recovery, never hidden software fallback. No pretrained model is run
by these commands. See [acceptance](../../docs/standard-attention/nm37-integration-review.md).

The standard control path uses AXI4Buffer without AXI4Fragmenter: XDMA Lite emits single-word accesses, and the scalar response ABI does not carry Fragmenter echo metadata. The control-path test uses actual generated buffer/adapter RTL with the real core; it stalls all memory inputs and does not test HBM traffic or clock-domain converters.

Physical build entry: [independent NM37 implementation](../../docs/standard-attention/physical-bringup.md). It creates fresh vendor IP and does not export/program a bitstream.
