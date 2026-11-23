# NM37 standard-attention integration contract

This document covers the experimental production-source connection of the already simulated `axi_control_attention` core. It is not evidence of routed timing, bitstream generation, CDC closure, or physical board operation. Fresh compile/elaboration results are recorded separately by the integration owner.

## Compile-time selection and array ownership

`StandardAttentionModeKey` defaults to false. `EmptyNM37Config` keeps the legacy `AXI4FSA` path. `StandardAttentionNM37Config` explicitly selects the alternative `AXI4StandardAttention` path in the same DUT `ClockSinkDomain`. The Scala `if` instantiates exactly one alternative, rather than constructing both and multiplexing their outputs. Existing legacy DMA/IFETCH are not instantiated inside the new standard core.

`StandardAttentionBlackBox` instantiates only `axi_control_attention`. The packaging step removes the elaboration-only `AutonomousAttentionParts` carrier and namespaces every other module definition. Generated helper variants can remain as unused definitions; only the hierarchy reachable from the production top is synthesized. The default legacy path must elaborate without `fsa.standardAttentionRTL` and must not load or hash a standard-attention package.

## Control path and address integrity

The new interface is SA01, not the legacy instruction FIFO. Its register page is 0x9000..0x90ff. The full-address AXI bridge checks the entire address before extracting the low byte. Its 32-bit transfers, ID echo, AW/W pairing, error draining, and sticky write-framing fault are specified in `control-bridge-contract.md`.

The NM37 XDMA Lite physical address bus is 32 bits. Its Scala blackbox port width is negotiated from the slave address map. Consequently, advertising only the 256-byte page can shrink the upstream physical port to 16 bits and alias high addresses before the bridge. The reviewed fix advertises the full 32-bit control aperture and requires `cp.addrBits == 32`, preserving all 32 XDMA address bits with exact page rejection inside the bridge. The generated XDMA and core connections must be checked, not just the local 64-bit SV port. Addresses above 32 bits cannot originate on this physical Lite interface; the standalone bridge tests additionally cover its 64-bit input contract.

Input control IDs must fit the four-bit core interface without truncation. Narrower response ports are safe only because the core echoes accepted IDs; high-bit assertions check that invariant. Lite has no exclusive access: the actual `XilinxAXI4Bundle.driveStandardAXI4` implementation ties absent Lite lock to zero (and drives cache/prot/qos). The similarly named uppercase-port helper is a different class and is not the XDMA path. Fresh elaboration must still establish that all consumed sidebands are driven.

## Memory path and fixed bounds

The standard core is a separate HBM crossbar master, with a 256-bit data bus and four allocated local IDs. It issues read IDs 0 and 1 for QK and V, and write ID 0. Local response IDs remain two bits so unknown IDs are not silently narrowed into a valid owner. The existing crossbar remaps this master's ID range independently of the host XDMA master.

HBM addresses are negotiated wider than the standard core's permitted allocation. The core independently restricts whole descriptor ranges to [0, 0x10000000), regardless of a caller-provided limit. Its 65-bit exclusive-end calculations reject overflow before any memory request. Only after this check may the adapter narrow the 64-bit address to the HBM address width; assertions on every valid AR/AW additionally require the address below 256 MiB and discarded bits zero. Both read and write data, byte strobes, burst lengths, sizes, responses and last indicators remain connected. QK/V readers and the writer cap requests at 16 beats of 32 bytes, matching the HBM node's 32..512-byte transfer support and avoiding 4-KiB crossings. Unused outgoing sidebands are explicitly initialized to zero.

Host tensor/instruction allocations must not overlap an active standard job. These fixed range checks do not provide ownership arbitration against concurrent host DMA writes. Error isolation and bounded-job draining retain the contracts in `shared-read-contract.md` and `board-guard-contract.md`.

## Reset and startup

The blackbox clock and reset come from the real DUT `ClockSinkDomain`; no testbench-only clock/reset is substituted. The existing HBM/APB startup and PCIe reset arrangement remains in the harness. The core's startup guard supplies 96 flush cycles after reset deassertion, and gates both sides of the control handshake until initialization completes. Flush propagates through the autonomous datapath to clear unreset pipeline tokens before descriptors can execute.

This is not a runtime cancellation interface. Reset must be coordinated with the fabric and all outstanding AR/R/AW/W/B transactions, including buffered control responses. A local core reset cannot safely discard ownership of external responses. Neither the data-path `busy` output nor a successful numerical simulation alone proves reset/CDC safety on the physical board.

## Reproducible RTL package

`prototypes/standard_attention/package_attention.sh` builds current Scala sources with the Chisel compiler plugin into a fresh output directory, elaborates current arithmetic, and invokes `package_attention.py`. The Python packager uses an explicit handwritten file list, expects exactly one generated source, removes exactly one carrier, rejects duplicate module definitions, namespaces helpers, and lints the delivered bundle itself. It records source hashes before/after, compiler/tool information, generated hashes, module renames and the single-file bundle hash. The BlackBox verifies the manifest schema, top, widths, fixed address parameters, sole file name, containment and SHA256 before adding that file.

This package is an auditable source snapshot, not proof that a commit alone is clean: its manifest records source status and hashes, including uncommitted inputs. A matching manifest/hash is integrity checking, not RTL semantic verification. Packaging does not run a numerical simulation or board test.

The current standalone packager requires an existing dependency JAR, Scala/Chisel cache, firtool, Verilator and NumPy Python. Its workstation defaults must be overridden on another machine through `FSA_TOOL_JAR`, `FSA_MAVEN_CACHE`, `CHISEL_FIRTOOL_PATH` and `FSA_CONST_PYTHON`. This stage is not yet a clean-machine dependency installer. No existing build output is overwritten.

## Review and remaining acceptance

Static review checks branch exclusivity, package isolation, interface mapping, fixed bounds, ID handling and reset wiring. The upstream address-width issue was identified during this review and corrected in the source with the full-range map and width requirement; generated RTL still needs an independent check before acceptance. Fresh integration compilation/elaboration must separately verify the standard hierarchy and unchanged default legacy selection. Final production acceptance still requires actual synthesis/implementation, resource/timing review, clock/reset/CDC analysis and a new explicitly programmed bitstream followed by numerical board tests. Earlier prototype runtime results must not be presented as those board results.

`run_nm37_elaboration.sh` adds a three-way elaboration check: the prior harness/config checkpoint, current legacy mode without the package property, and standard mode with the verified package. Baseline compilation reuses current non-harness sources, so a bit-for-bit legacy RTL comparison demonstrates isolation of this integration change, not equivalence against every historical A150 artifact. `run_packaged_attention.sh` runs the actual delivered bundle through the full-address AXI numerical/fault test with no external SV defines; until its result is recorded, standalone unnamespaced runtime results alone do not validate packaging semantics.
