# Fresh standard-attention RTL package

This packager produces the isolated `axi_control_attention` hierarchy for the
optional Scala BlackBox. It does not create a bitstream or run the arithmetic
regression, and it does not enable the optional hardware in an existing design.

```bash
# Configure the same Java, Scala-cache, firtool and NumPy environment as the
# standalone full-attention runner. The destination MUST NOT already exist.
bash prototypes/standard_attention/package_attention.sh /tmp/attention-package-attempt01
(cd /tmp/attention-package-attempt01 && sha256sum -c SHA256SUMS)
# Supply to the optional BlackBox's elaboration process:
# -Dfsa.standardAttentionRTL=/tmp/attention-package-attempt01
```

Every run compiles the current Scala sources with the current Chisel plugin and
elaborates `GenerateAutonomousAttention` into that new destination. Current-source
class-origin checks prevent the bootstrap dependency JAR from silently supplying
old FSA or EasyFloat implementations. No previously generated `/tmp` RTL is used.
`FSA_TOOL_JAR`, `FSA_MAVEN_CACHE`, `CHISEL_FIRTOOL_PATH`, and `FSA_CONST_PYTHON`
provide explicit overrides for the bootstrap dependencies and tool locations.
The arithmetic implementation uses the fixed 64-piece exponent approximation and
improved reciprocal seed required by the full attention acceptance runner.

The result contains:

- `standard_attention_core.sv`: the only file compiled by the BlackBox.
- `manifest.json`: top, interface widths, default address parameters, source/tool
  provenance, exact input files, module renaming and delivered-file SHA256.
- `files.f` and `SHA256SUMS`: portable relative file list and delivery checksums.
- `rtl/AutonomousAttentionParts.sv`: the fresh, unchanged generated source.
- `sources/handwritten/`: exact sealed handwritten hierarchy inputs.
- Compile, elaboration, tool-version, bundle-lint and source-verification logs.

The handwritten source list is explicit; simulation shells, core stubs and test
benches are never included. The generated file inventory is checked exactly.
The elaboration-only `AutonomousAttentionParts` carrier module is removed from
the delivered hierarchy. The external top remains `axi_control_attention`; all
other module identifiers and their references receive `ICTStandardAttention_`
prefixes to avoid collisions with legacy Chisel-generated PE, FMA and controller
modules. Renaming is token-aware and leaves comments and strings unchanged.
The manifest records the complete renaming map. Three integration macros are
defined inside the single delivered compilation unit and undefined at its end.

The delivered bundle is linted directly, without external integration defines.
Original input hashes are verified before and after packaging. A manifest is
written only after fresh generation, input consistency and delivered-bundle lint
succeed. Failed attempts remain in their own directories for diagnosis; retry in
a different new destination. Never overwrite an accepted package or manufacture
its manifest. Copying the single RTL file without its manifest and checksums loses
the required provenance.

Manifest physical/control addresses describe the top's **defaults**, not proof
of an attached board's wiring. A BlackBox may instantiate the top with checked
parameters. Production address mapping, reset coordination, CDC, resource/timing
closure and board testing remain separate acceptance steps. Packaging/lint alone
does not establish arithmetic equivalence of the namespaced bundle; use the
full real-core acceptance and integration checks before deployment.
