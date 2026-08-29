"""Zip a published Windows app into Disk Installer/Windows/Current."""

from __future__ import annotations

import hashlib
import shutil
from datetime import datetime, timezone
from pathlib import Path

from studio.config import SETTINGS


def publish_zip(project_name: str, publish_dir: Path, version: str = "1.0.16") -> Path:
    out_root = SETTINGS.installer_out.expanduser()
    current = out_root / "Current"
    archive = out_root / "Archive"
    current.mkdir(parents=True, exist_ok=True)
    archive.mkdir(parents=True, exist_ok=True)

    zip_name = f"DISK-{version}-Windows.zip"
    dest = current / zip_name

    for existing in current.glob("DISK-*-Windows.zip"):
        if existing.name != zip_name:
            shutil.copy2(existing, archive / existing.name)
            sha = Path(str(existing) + ".sha256")
            if sha.is_file():
                shutil.copy2(sha, archive / sha.name)

    staging = current / ".stage"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir()
    if publish_dir.is_dir():
        shutil.copytree(publish_dir, staging / "DISK", dirs_exist_ok=True)
    else:
        raise FileNotFoundError(f"Publish directory missing: {publish_dir}")

    readme = staging / "DISK" / "README.txt"
    readme.parent.mkdir(parents=True, exist_ok=True)
    readme.write_text(
        f"D.I.S.K for Windows {version}\n"
        "Windows 11 Fluent shell (Mica + NavigationView).\n"
        "Unzip and run DISK.exe. First launch downloads CPython 3.13 into\n"
        "%LOCALAPPDATA%\\D.I.S.K — user data is kept across upgrades.\n",
        encoding="utf-8",
    )

    if dest.exists():
        dest.unlink()
    shutil.make_archive(str(dest.with_suffix("")), "zip", staging)
    shutil.rmtree(staging, ignore_errors=True)

    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    (current / f"{zip_name}.sha256").write_text(f"{digest}  {zip_name}\n", encoding="utf-8")
    latest = current / "DISK-Windows-latest.zip"
    shutil.copy2(dest, latest)
    (current / "DISK-Windows-latest.zip.sha256").write_text(
        f"{digest}  DISK-Windows-latest.zip\n", encoding="utf-8"
    )

    notes = current / "RELEASE_NOTES.txt"
    notes.write_text(
        f"# D.I.S.K Windows {version} — Fluent Win11 shell\n\n"
        f"Built {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ')} via CrossForge Windows Builder.\n"
        f"Native Avalonia + FluentAvalonia UI. Desktop analysis core {version}.\n",
        encoding="utf-8",
    )
    (current / "README.txt").write_text(
        f"D.I.S.K Windows {version}\n"
        f"Unzip {zip_name} and run DISK.exe on Windows 10/11.\n",
        encoding="utf-8",
    )
    return dest
