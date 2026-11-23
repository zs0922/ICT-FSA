# Clean-source generator reproduction audit

The standard-attention prototype is not yet a clean-machine release. Its
generation scripts default to a historical bootstrap JAR, then compile current
FSA, EasyFloat and board Scala sources ahead of that JAR. Frozen source/package
hashes support the recorded experiments, but do not replace a source rebuild.

## Existing provenance and environment

- Bootstrap directory: `inst-fetch-resetfix02`, source record
  `d90ed6ab390e20171f2f9fe2333378ba667e33a0`.
- Its integrity JSON points to the preceding `inst-fetch-resetfix01/generator.jar`,
  with recorded SHA256
  `217d1b78223a8ec99eeacf55bd0e911c2f9c1a06f3542f85824cbfc22bedf99b`.
  This historical record alone is not a new hash check of the default file.
- Current PV candidate elaboration `ZQUzWT/versions.txt` records **OpenJDK
  21.0.13.1**, not the legacy README's JDK20.0.2, and firtool1.75.0.
  Direct Scala invocation working on JDK21 does not prove sbt1.8.2's parser
  works on that JDK. Keep these tool paths distinct in acceptance records.

## Isolated rebuild in progress

New detached checkout:
`/home/zhangsi/tmp/FSA-m1/standard-clean-source01`, commit `33ae5412`.
Existing source/build trees are not modified. Dependency objects are copied
from `a150-inst-fetch` using the repository initializer's `--local-source`;
it checks the lock pins and uses no hardlinks or Git alternates. A preliminary
read-only check found all 172 locked commits in that local source. Completion
still requires the initializer's own report and exit status.

```bash
python3 scripts/ict_deps.py \
  --root /home/zhangsi/tmp/FSA-m1/standard-clean-source01 \
  --local-source /home/zhangsi/tmp/FSA-m1/a150-inst-fetch \
  --report /tmp/fsa-standard-clean-dependencies01.json
```

Live restore log: `/tmp/fsa-standard-clean-dependencies01.log`. This local-copy
experiment tests the pinned-source build without a new network download; it
does not establish availability of upstream URLs on another server.

Required next gates: full assembly without the historical JAR; generation using
the newly built JAR; package and board structural comparison; appropriate core
regressions. Existing routed candidates remain tied to their original frozen
inputs until those comparisons complete. Do not replace a running job's JAR or
declare its result to have come from this new build.

## Assembly experiment scheduled after dependency validation

`/tmp/fsa-standard-clean-assembly01.sh` waits behind the completed dependency
report (172 pins, expected source commit) before compiling. The separate
launcher is `/tmp/fsa-standard-clean-assembly01-launch.log`; new output is
`/tmp/fsa-standard-clean-assembly01`. It has a 30-minute dependency-wait timeout
and records assembly exit status, Java version, dependency identity, source
status before/after, and JAR hash on success. No historical JAR is an input.

This experiment deliberately uses installed OpenJDK17.0.21.1 with sbt1.8.2,
four active processors and an 8-GiB heap. It is a compatibility experiment,
not a claim to reproduce the legacy JDK20 environment. Existing sbt boot/Ivy
and Coursier download caches may be reused; source `target` directories and
assembly output are new. A successful assembly alone will not establish
RTL equivalence or physical acceptance.

## Dependency restore accepted

Initializer exits 0 with all 172 pinned dependencies restored in the new
checkout. The complete report and compressed log are in
`evidence/clean-source-dependencies`, together with the exact assembly
experiment script. The root remains at `33ae5412`; no old source or result
was changed. Full assembly and hardware comparison remain pending.

## Full source assembly accepted (JDK17 experiment)

Assembly exits 0, with no tracked/untracked source changes before or after.
sbt reports 224 seconds for its task. New JAR:
`/tmp/fsa-standard-clean-assembly01/generator.jar`, SHA256
`4257a860737bc69aff04380a095ea955a2c81371670f12b97bed9ee612a3e811`.
All sources compile under recorded OpenJDK17.0.21.1; compiler deprecation
warnings are retained in `evidence/clean-source-assembly/assembly.log.gz`.
This does not certify a JDK20 build.

Regeneration using `FSA_TOOL_JAR` set to this new JAR is running from the
isolated checkout, targeting `/tmp/fsa-package-clean-source01`. Its generated
RTL must still be compared with the PV-prefetch candidate and board elaborated.
No live implementation input has been replaced.

## Clean-source package accepted

Package generation exits 0, including 57-module packaging/lint and source hash
verification. `standard_attention_core.sv` is byte-identical to the previous
PV-prefetch package, bundle SHA256
`f0ae4ed08c49598a99a2bc82d08c7813c3aa95b8da98858427a8ce0000ed847c`.
Evidence: `evidence/clean-source-package`. New JAR generation therefore preserves
this attention RTL; it does not yet prove the entire board shell identical.
Board elaboration with this JAR is running; launch log
`/tmp/fsa-clean-source-elaboration01-launch.log`.

## Board regeneration accepted

`Xq2Rdk` exits 0; post-run source hashes and structural audit pass. Against
PV-prefetch's original `ZQUzWT`, all98 legacy RTL directory files and all43
standard RTL directory files are byte-identical. Two baseline files differ
only in temporary source-comment directory names (exact substitution checked).
Generated board IP Tcl, SDC and configuration JSON are also byte-identical.
Evidence: `evidence/clean-source-elaboration`.

Thus the rebuilt JAR can regenerate this candidate's core and board hardware
without changing the implementation inputs. This permits retaining its existing
RTL-based numerical and physical experiments with explicit provenance; it does
not turn pending physical runs into passes. A portable entry and end-user
environment instructions still need consolidation before a release claim.
