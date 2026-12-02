"""Shared helpers for deterministic repo-local UV cache configuration."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path
from typing import Mapping

REPO_ROOT = Path(__file__).resolve().parent
DEFAULT_UV_CACHE_DIR = REPO_ROOT / ".codegraphcontext" / ".uv-cache"


def repo_uv_cache_dir(env: Mapping[str, str] | None = None) -> Path:
    """Return the repo-local UV cache directory, creating it on demand."""
    source = env or os.environ
    cache_dir = Path(source.get("UV_CACHE_DIR", str(DEFAULT_UV_CACHE_DIR))).expanduser()
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def repo_uv_env(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Return a copy of env with UV_CACHE_DIR pinned to the repo-local cache."""
    merged = dict(os.environ if env is None else env)
    merged["UV_CACHE_DIR"] = str(repo_uv_cache_dir(merged))
    return merged


def target_execution_env(target_root: Path) -> dict[str, str]:
    """Use a target's preinstalled environment without inheriting Foundation's virtualenv."""
    env = dict(os.environ)
    foundation_venv = Path(sys.prefix) if sys.prefix != sys.base_prefix else REPO_ROOT / ".venv"
    entries = [
        entry for entry in env.get("PATH", os.defpath).split(os.pathsep)
        if entry != str(foundation_venv / "bin")
    ]
    for key in ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT"):
        if env.get(key) == str(foundation_venv):
            env.pop(key)
    target_venv = target_root / ".venv"
    if (target_venv / "bin" / "python").is_file():
        entries.insert(0, str(target_venv / "bin"))
        env["VIRTUAL_ENV"] = str(target_venv)
    env["PATH"] = os.pathsep.join(entries)
    return env


def target_python(target_root: Path) -> Path | None:
    """Find preinstalled target Python in its virtualenv or on its clean PATH."""
    path = target_execution_env(target_root)["PATH"]
    executable = shutil.which("python", path=path) or shutil.which("python3", path=path)
    return Path(executable).absolute() if executable else None
