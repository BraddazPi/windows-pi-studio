"""Snap-safe writable paths for settings and credentials."""

from __future__ import annotations

import os
from pathlib import Path


def snap_user_data() -> Path | None:
    raw = os.environ.get("SNAP_USER_DATA", "").strip()
    return Path(raw) if raw else None


def writable_config_dir(name: str = "crossforge") -> Path:
    snap = snap_user_data()
    if snap:
        path = snap / "config" / name
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
        path = Path(base) / "crossforge" / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def ai_env_path() -> Path:
    slug = os.environ.get("CROSSFORGE_PRODUCT", "studio").strip() or "studio"
    return writable_config_dir(slug) / "ai.env"


def cursor_auth_path() -> Path:
    return writable_config_dir("cursor") / "auth.json"


def load_persisted_env(*, root: Path) -> None:
    """Load persisted AI settings; prefer snap-writable path over read-only root .env."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    for path in (ai_env_path(), root / ".env"):
        if path.is_file():
            load_dotenv(path)
            return


def default_under_snap_user(subdir: str) -> str | None:
    snap = snap_user_data()
    if not snap:
        return None
    path = snap / subdir
    path.mkdir(parents=True, exist_ok=True)
    return str(path)
