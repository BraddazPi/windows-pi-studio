#!/usr/bin/env python3
"""Smoke: CrossForge Windows Builder layout + DISK template present (no pip deps)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
disk = ROOT / "templates" / "disk-windows"
checks = [
    disk / "Disk.Windows.csproj",
    disk / "Views" / "MainWindow.axaml",
    disk / "PARITY_CHECKLIST.md",
    disk / "Resources" / "win_bridge.py",
    disk / "Resources" / "runtime.json",
    ROOT / "studio" / "config.py",
    ROOT / "studio" / "desktop_app.py",
    ROOT / "scripts" / "windows-pi-studio",
]
missing = [str(p) for p in checks if not p.is_file()]
if missing:
    raise SystemExit("MISSING:\n" + "\n".join(missing))
print("OK CrossForge Windows Builder smoke")
print(f"  root={ROOT}")
print(f"  disk-windows={disk}")
print(f"  live={Path.home() / 'Documents' / 'PiWindowsStudio' / 'DISK'}")
