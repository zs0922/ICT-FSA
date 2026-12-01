#!/usr/bin/env python3
"""Assemble only the current fresh elaboration; invoked by package_attention.sh."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

HANDWRITTEN = (
    "score_tile.sv", "score_capture.sv", "controller_score_capture.sv",
    "score_finalize.sv", "controller_score_finalize.sv", "online_softmax.sv",
    "controller_online_softmax.sv", "pv_accumulate.sv", "normalize.sv",
    "controller_attention.sv", "memory_controller_attention.sv",
    "writeback_controller_attention.sv", "autonomous_attention.sv",
    "attention_shared_read.sv", "shared_autonomous_attention.sv",
    "guarded_mmio_attention.sv", "attention_control_bridge.sv",
    "axi_control_attention.sv", "attention_board_guard.sv",
    "attention_startup_guard.sv", "attention_write_id_guard.sv", "attention_mmio.sv", "attention_metrics.sv",
)
GENERATED = ("AutonomousAttentionParts.sv",)
TOP = "axi_control_attention"
PREFIX = "ICTStandardAttention_"
DEFINES = ("FSA_INTEGRATED_FINALIZE", "FSA_INTEGRATED_ONLINE", "FSA_INTEGRATED_PV", "FSA_NORMALIZE_PRODUCT_PIPELINE")
TOKEN = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|[A-Za-z_$][A-Za-z0-9_$]*', re.S)

def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def clean(text: str) -> str:
    return TOKEN.sub(lambda m: " " * len(m[0]) if m[0].startswith(("//", "/*", '"')) else m[0], text)

def verify_sources(path: Path) -> dict[str, str]:
    records = {}
    for line in path.read_text().splitlines():
        sha, name = line.split("  ", 1)
        if not re.fullmatch("[0-9a-f]{64}", sha) or digest(Path(name)) != sha:
            raise RuntimeError(f"Source changed since compile began: {name}")
        records[name] = sha
    return records

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    root, out = a.root.resolve(), a.out.resolve()
    if (out / "manifest.json").exists() or (out / "standard_attention_core.sv").exists():
        raise RuntimeError("Refusing to replace an existing package")
    sources = verify_sources(out / "source-sha256.txt")
    generated_actual = tuple(sorted(p.name for p in (out / "rtl").glob("*.sv")))
    if generated_actual != GENERATED:
        raise RuntimeError(f"Unexpected generated RTL files: {generated_actual}; expected {GENERATED}")
    input_paths = [out / "rtl" / name for name in GENERATED]
    hand_dir = out / "sources" / "handwritten"
    hand_dir.mkdir(parents=True, exist_ok=False)
    for name in HANDWRITTEN:
        src = root / "prototypes" / "standard_attention" / name
        if str(src) not in sources:
            raise RuntimeError(f"Unsealed handwritten input: {src}")
        dst = hand_dir / name
        shutil.copyfile(src, dst)
        if digest(dst) != sources[str(src)]:
            raise RuntimeError(f"Handwritten input changed while copying: {src}")
        input_paths.append(dst)
    texts = [p.read_text() for p in input_paths]
    # The elaboration-only carrier instantiates all needed child variants but is
    # not part of the packaged hierarchy. Remove exactly its module body.
    carrier_pattern = re.compile(r"(?ms)^module AutonomousAttentionParts\b.*?^endmodule\b[^\n]*\n?")
    texts[0], removed = carrier_pattern.subn("", texts[0])
    if removed != 1:
        raise RuntimeError(f"Expected exactly one elaboration carrier, found {removed}")
    definitions = []
    for text in texts:
        definitions.extend(re.findall(r"\bmodule\s+([A-Za-z_$][A-Za-z0-9_$]*)", clean(text)))
    if len(definitions) != len(set(definitions)) or definitions.count(TOP) != 1:
        raise RuntimeError("Duplicate module definitions or missing unique production top")
    rename = {name: PREFIX + name for name in definitions if name != TOP}
    def rewrite(text: str) -> str:
        return TOKEN.sub(lambda m: rename.get(m[0], m[0]), text)
    content = ["// Generated package: do not edit. See manifest.json for inputs and renaming.\n"]
    for macro in DEFINES:
        content.append(f"`define {macro}\n")
    for path, text in zip(input_paths, texts):
        content.append(f"\n// Packaged input: {path.relative_to(out)}\n")
        content.append(rewrite(text))
        content.append("\n")
    for macro in DEFINES:
        content.append(f"`undef {macro}\n")
    bundle = out / "standard_attention_core.sv"
    bundle.write_text("".join(content))
    # Lint the delivered file itself, with no external define flags or stale RTL.
    with (out / "package-lint.log").open("w") as log:
        subprocess.run(["verilator", "--lint-only", "--top-module", TOP, str(bundle)],
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    verify_sources(out / "source-sha256.txt")
    source_snapshot = {str(Path(k).relative_to(root)) if Path(k).is_relative_to(root) else k: v
                       for k, v in sources.items()}
    manifest = {
        "schema_version": 1, "top": TOP, "data_bits": 256, "control_data_bits": 32,
        "physical_base": 0, "physical_limit": 268435456, "control_page_base": 36864,
        "rtl_files": [bundle.name], "sha256": {bundle.name: digest(bundle)},
        "source_commit": subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip(),
        "source_status": subprocess.check_output(["git", "-C", str(root), "status", "--porcelain", "--untracked-files=normal"], text=True),
        "source_sha256": source_snapshot,
        "generated_files": {str(p.relative_to(out)): digest(p) for p in input_paths[:len(GENERATED)]},
        "handwritten_files": {str(p.relative_to(out)): digest(p) for p in input_paths[len(GENERATED):]},
        "module_renaming": rename, "removed_elaboration_carrier": "AutonomousAttentionParts",
        "compile_defines": list(DEFINES), "tool_versions": (out / "versions.txt").read_text(),
        "compiler_sha256": (out / "compiler-sha256.txt").read_text(),
        "constant_python": (out / "constant-python.log").read_text(),
        "validation": {"source_before_after": "passed", "delivered_bundle_lint": "passed",
                       "simulation": "not_run_by_packager", "board": "not_run_by_packager"},
    }
    (out / "files.f").write_text(bundle.name + "\n")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    (out / "SHA256SUMS").write_text("".join(f"{digest(out/name)}  {name}\n" for name in
                                            [bundle.name, "manifest.json", "files.f"]))
    print(json.dumps({"package": str(out), "top": TOP, "modules": len(definitions),
                      "bundle_sha256": digest(bundle), "status": "packaged_and_linted"}))

if __name__ == "__main__":
    main()
