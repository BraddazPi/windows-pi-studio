"""Build / publish Windows apps with `dotnet publish` when the SDK is present."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from studio.config import SETTINGS
from studio.packager import publish_zip
from studio.runtime_embed import embed_desktop_runtime

RID_OK = {"win-x64", "win-arm64"}


def _dotnet() -> str | None:
    local = SETTINGS.dotnet_root / "dotnet"
    if local.is_file():
        return str(local)
    return shutil.which("dotnet")


def ensure_dotnet(*, auto_install: bool | None = None) -> str | None:
    """Return path to dotnet, optionally installing the studio-pinned SDK."""
    found = _dotnet()
    if found:
        return found
    if auto_install is None:
        auto_install = os.environ.get("WPS_AUTO_INSTALL_DOTNET", "1") == "1"
    if not auto_install:
        return None
    script = Path(__file__).resolve().parents[1] / "scripts" / "install-dotnet.sh"
    if not script.is_file():
        return None
    proc = subprocess.run(["bash", str(script)], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return None
    return _dotnet()


def run_build_sync(project: str, task: str = "build", rid: str = "win-x64") -> dict:
    from studio.licensing.gate import ensure_premium_sync

    feature = "publish_release" if task == "publish" else "cross_compile_build"
    ensure_premium_sync(feature)
    rid = rid if rid in RID_OK else SETTINGS.default_rid
    proj_dir = SETTINGS.projects_dir / project
    meta = proj_dir / ".wps" / "project.json"
    if not meta.is_file():
        return {"status": "error", "output": f"Project not found: {project}"}

    csproj = _find_csproj(proj_dir)
    if csproj is None:
        return {"status": "error", "output": "No .csproj in project"}

    notes = []
    if (proj_dir / "Resources").is_dir() or project.upper() == "DISK":
        notes.append(embed_desktop_runtime(proj_dir))

    dotnet = ensure_dotnet()
    out_dir = proj_dir / ".wps" / "build" / rid
    if dotnet:
        env = os.environ.copy()
        env["DOTNET_ROOT"] = str(Path(dotnet).parent)
        env["DOTNET_CLI_HOME"] = str(SETTINGS.toolchain_dir / "dotnet-home")
        env["DOTNET_CLI_TELEMETRY_OPTOUT"] = "1"
        nuget_cache = SETTINGS.toolchain_dir / "nuget-cache"
        nuget_cache.mkdir(parents=True, exist_ok=True)
        env["NUGET_PACKAGES"] = str(nuget_cache)
        # Prefer the Pi's real network over Cursor sandbox proxies when present.
        for key in (
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "http_proxy",
            "https_proxy",
            "ALL_PROXY",
            "all_proxy",
        ):
            env.pop(key, None)
        cmd = [
            dotnet,
            "publish",
            str(csproj),
            "-c",
            "Release",
            "-r",
            rid,
            "--self-contained",
            "true",
            "-o",
            str(out_dir),
            "-p:NuGetAudit=true",
            "-p:NuGetAuditLevel=low",
            "-p:NuGetAuditMode=all",
            "-warnaserror:NU1901,NU1902,NU1903,NU1904",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, check=False)
        log = (proc.stdout or "") + (proc.stderr or "")
        notes.append(log[-8000:])
        if proc.returncode != 0:
            # Never ship a Windows build that restored with known CVEs
            # (NU1901–NU1904 are WarningsAsErrors via Directory.Build.props).
            return {"status": "error", "output": "\n".join(notes), "rid": rid}
        if any(code in log for code in ("NU1901", "NU1902", "NU1903", "NU1904")):
            return {
                "status": "error",
                "output": (
                    "Blocked: NuGet vulnerability advisory in dependency graph.\n"
                    "Zero-tolerance policy — fix or upgrade the package, then republish.\n\n"
                    + "\n".join(notes)
                ),
                "rid": rid,
            }
        status = "ok"
    else:
        notes.append(
            ".NET SDK missing — run ./scripts/install-dotnet.sh "
            "(or POST /toolchain/dotnet/install) so this machine can cross-compile Windows apps."
        )
        out_dir.mkdir(parents=True, exist_ok=True)
        # Source pack still useful: copy project minus build junk
        for item in proj_dir.iterdir():
            if item.name in {".wps", "bin", "obj", ".git"}:
                continue
            dest = out_dir / item.name
            if item.is_dir():
                if dest.exists():
                    shutil.rmtree(dest)
                shutil.copytree(item, dest)
            else:
                shutil.copy2(item, dest)
        (out_dir / "BUILD-ON-WINDOWS.txt").write_text(
            "Install .NET 8 SDK via CrossForge Windows Builder:\n"
            "  cd ~/Projects/windows-pi-studio && ./scripts/install-dotnet.sh\n"
            f"Then:  dotnet publish -c Release -r {rid} --self-contained true\n",
            encoding="utf-8",
        )
        status = "ok"

    if task == "publish":
        version = "1.0.16"
        ver_file = proj_dir / "VERSION"
        if ver_file.is_file():
            version = ver_file.read_text(encoding="utf-8").strip() or version
        zip_path = publish_zip(project, out_dir, version=version)
        notes.append(f"Published {zip_path}")

    return {"status": status, "output": "\n".join(notes), "rid": rid, "out": str(out_dir)}


def _find_csproj(project_dir: Path) -> Path | None:
    matches = list(project_dir.glob("*.csproj"))
    if matches:
        return matches[0]
    nested = list(project_dir.glob("*/*.csproj"))
    return nested[0] if nested else None
