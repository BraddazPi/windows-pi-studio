"""Embed the desktop D.I.S.K analysis runtime into a Windows app Resources folder."""

from __future__ import annotations

import shutil
import tarfile
from pathlib import Path

from studio.config import SETTINGS

PARITY_NAME = "WINDOWS_PARITY_VERSION"


def _desktop_parity_version(root: Path) -> str:
    """Track the Pi master VERSION so Windows rebuilds stay in lockstep with ~/disk."""
    for candidate in (root / "VERSION", Path.home() / "disk" / "VERSION"):
        if candidate.is_file():
            text = candidate.read_text(encoding="utf-8").strip()
            if text:
                return text
    return "0.0.0"


def embed_desktop_runtime(project_dir: Path) -> str:
    dest = project_dir / "Resources" / "desktop_runtime"
    dest.mkdir(parents=True, exist_ok=True)

    if SETTINGS.disk_root is None:
        return "Runtime embed skipped — set WPS_DISK_ROOT to enable optional companion runtime."

    root = SETTINGS.disk_root.expanduser()
    parity = _desktop_parity_version(root)
    (dest / PARITY_NAME).write_text(parity + "\n", encoding="utf-8")

    if not root.is_dir():
        readme = dest / "README.txt"
        if not (dest / "disk_runtime.tar.gz").is_file():
            readme.write_text(
                "No desktop runtime was found at WPS_DISK_ROOT "
                f"({root}). Place disk_runtime.tar.gz in Resources/desktop_runtime/.\n",
                encoding="utf-8",
            )
        return f"Runtime embed skipped — {root} missing."

    archive = dest / "disk_runtime.tar.gz"
    if archive.is_file() and archive.stat().st_size > 64:
        return f"Using existing runtime archive {archive} (parity {parity})"

    include = []
    for name in ("src", "config", "models", "data", "VERSION"):
        candidate = root / name
        if candidate.exists():
            include.append(candidate)
    if not include:
        return f"Runtime root {root} has no src/config/models — skipped."

    tmp = dest / ".runtime-stage"
    if tmp.exists():
        shutil.rmtree(tmp)
    inner = tmp / "disk_runtime"
    inner.mkdir(parents=True)
    for item in include:
        target = inner / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True, ignore=_ignore_heavy)
        else:
            shutil.copy2(item, target)
    (inner / PARITY_NAME).write_text(parity + "\n", encoding="utf-8")

    with tarfile.open(archive, "w:gz") as tf:
        tf.add(inner, arcname="disk_runtime")
    shutil.rmtree(tmp, ignore_errors=True)
    return f"Embedded desktop runtime {parity} from {root} → {archive}"


def _ignore_heavy(directory: str, names: list[str]) -> set[str]:
    skip = {
        "__pycache__",
        ".git",
        ".venv",
        "venv",
        "node_modules",
        ".pytest_cache",
        "packaging",
        "dist",
        "build",
    }
    return {n for n in names if n in skip or n.endswith(".pyc")}
