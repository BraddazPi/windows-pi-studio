from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

from studio.app_paths import default_under_snap_user, load_persisted_env  # noqa: E402

load_persisted_env(root=ROOT)

from studio.product import DEFAULT_PROJECTS_DIR  # noqa: E402


def _projects_default() -> str:
    return str(Path.home() / "Documents" / DEFAULT_PROJECTS_DIR)


def _disk_root_default() -> str:
    return os.environ.get("WPS_DISK_ROOT", "")


def _installer_out_default() -> str:
    return str(Path.home() / "Documents" / DEFAULT_PROJECTS_DIR / "Releases")


@dataclass(frozen=True)
class Settings:
    host: str = field(default_factory=lambda: os.environ.get("WPS_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.environ.get("WPS_PORT", "8767")))
    projects_dir: Path = field(
        default_factory=lambda: Path(
            os.environ.get("WPS_PROJECTS_DIR", _projects_default())
        )
    )
    templates_dir: Path = field(default_factory=lambda: ROOT / "templates")
    toolchain_dir: Path = field(
        default_factory=lambda: Path(
            os.environ.get(
                "WPS_TOOLCHAIN_DIR",
                default_under_snap_user("toolchain") or str(ROOT / "toolchain"),
            )
        )
    )
    dotnet_root: Path = field(
        default_factory=lambda: Path(
            os.environ.get(
                "DOTNET_ROOT",
                str(Path(os.environ.get("WPS_TOOLCHAIN_DIR", str(ROOT / "toolchain"))) / "dotnet"),
            )
        )
    )
    cursor_api_key: str | None = field(
        default_factory=lambda: os.environ.get("CURSOR_API_KEY")
    )
    default_model: str = field(
        default_factory=lambda: os.environ.get("WPS_MODEL", "composer-2.5")
    )
    default_rid: str = field(
        default_factory=lambda: os.environ.get("WPS_DEFAULT_RID", "win-x64")
    )
    disk_root: Path | None = field(
        default_factory=lambda: (
            Path(p) if (p := _disk_root_default()) else None
        )
    )
    installer_out: Path = field(
        default_factory=lambda: Path(
            os.environ.get("WPS_INSTALLER_OUT", _installer_out_default())
        )
    )


SETTINGS = Settings()

__all__ = ["ROOT", "SETTINGS", "Settings"]
