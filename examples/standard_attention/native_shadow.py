"""Explicit native helper loading. No implicit build, search path or fallback."""
import importlib.util
from pathlib import Path

def load(path):
    path=Path(path).resolve(strict=True)
    spec=importlib.util.spec_from_file_location('_sa01_native',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module
