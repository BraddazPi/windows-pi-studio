"""Project lifecycle for CrossForge Windows Builder (.wps metadata)."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import os

from studio.config import SETTINGS
from studio.models import GuiNode, ProjectCreate, ProjectInfo, ScreenSpec, WidgetKind
from studio.product import INCLUDE_DISK_TEMPLATES, PRODUCT_NAME


def _safe_project_dir(name: str) -> Path:
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name):
        raise ValueError("Invalid project name")
    path = (SETTINGS.projects_dir / name).resolve()
    if not str(path).startswith(str(SETTINGS.projects_dir.resolve())):
        raise ValueError("Invalid project path")
    return path


def list_projects() -> list[ProjectInfo]:
    SETTINGS.projects_dir.mkdir(parents=True, exist_ok=True)
    out: list[ProjectInfo] = []
    for child in sorted(SETTINGS.projects_dir.iterdir()):
        meta = child / ".wps" / "project.json"
        if not child.is_dir() or not meta.exists():
            continue
        data = json.loads(meta.read_text(encoding="utf-8"))
        out.append(
            ProjectInfo(
                name=data["name"],
                path=str(child),
                bundle_id=data.get("bundle_id", ""),
                template=data.get("template", ""),
                app_label=data.get("app_label", data["name"]),
                has_gui=(child / ".wps" / "gui.json").exists(),
                product_name=data.get("product_name") or data["name"],
            )
        )
    return out


def get_project(name: str) -> ProjectInfo:
    path = _safe_project_dir(name)
    meta = path / ".wps" / "project.json"
    if not meta.exists():
        raise FileNotFoundError(f"Project not found: {name}")
    data = json.loads(meta.read_text(encoding="utf-8"))
    return ProjectInfo(
        name=data["name"],
        path=str(path),
        bundle_id=data.get("bundle_id", ""),
        template=data.get("template", ""),
        app_label=data.get("app_label", data["name"]),
        has_gui=(path / ".wps" / "gui.json").exists(),
        product_name=data.get("product_name") or data["name"],
    )


def create_project(req: ProjectCreate) -> ProjectInfo:
    from studio.licensing.gate import ensure_premium_sync

    ensure_premium_sync("unlimited_projects")
    dest = _safe_project_dir(req.name)
    if dest.exists():
        raise FileExistsError(f"Project already exists: {req.name}")

    template = SETTINGS.templates_dir / req.template
    if not template.is_dir():
        raise FileNotFoundError(f"Unknown template: {req.template}")

    shutil.copytree(template, dest)
    _apply_placeholders(dest, req)

    wps = dest / ".wps"
    wps.mkdir(parents=True, exist_ok=True)
    product = req.product_name or req.name
    meta = {
        "name": req.name,
        "bundle_id": req.bundle_id,
        "template": req.template,
        "app_label": req.app_label,
        "product_name": product,
        "rid": SETTINGS.default_rid,
    }
    (wps / "project.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    from studio.ai_config import load_ai_settings
    from studio.assistant_connect import write_project_assistant_doc
    from studio.product import PRODUCT_NAME, PRODUCT_SLUG

    try:
        ai = load_ai_settings(
            product_name=PRODUCT_NAME,
            product_slug=PRODUCT_SLUG,
            metadata_dir="wps",
            default_model=SETTINGS.default_model,
        )
        write_project_assistant_doc(str(dest), ai)
    except Exception:
        pass

    if req.template == "avalonia-blank":
        default_gui = ScreenSpec(
            name="Main",
            root=GuiNode(
                id="root",
                kind=WidgetKind.column,
                props={"padding": 24, "gap": 16},
                children=[
                    GuiNode(
                        id="title",
                        kind=WidgetKind.text,
                        props={"text": req.app_label, "size": 28, "weight": "bold"},
                    ),
                    GuiNode(
                        id="subtitle",
                        kind=WidgetKind.text,
                        props={"text": f"Built with {PRODUCT_NAME}", "size": 15},
                    ),
                    GuiNode(
                        id="cta",
                        kind=WidgetKind.button,
                        props={"text": "Get started"},
                    ),
                ],
            ),
        )
        (wps / "gui.json").write_text(default_gui.model_dump_json(indent=2), encoding="utf-8")
        from studio.codegen import write_axaml_from_gui

        write_axaml_from_gui(dest, default_gui)

    return get_project(req.name)


def list_templates() -> list[str]:
    if not SETTINGS.templates_dir.exists():
        return []
    include_disk = os.environ.get("WPS_INCLUDE_DISK_TEMPLATES", "").lower() in {
        "1",
        "true",
        "yes",
    } or INCLUDE_DISK_TEMPLATES
    out: list[str] = []
    for p in sorted(SETTINGS.templates_dir.iterdir()):
        if not p.is_dir() or p.name.startswith("."):
            continue
        if p.name.startswith("disk-") and not include_disk:
            continue
        out.append(p.name)
    return out


def _apply_placeholders(dest: Path, req: ProjectCreate) -> None:
    product = req.product_name or req.name
    replacements = {
        "{{PROJECT_NAME}}": req.name,
        "{{APP_LABEL}}": req.app_label,
        "{{BUNDLE_ID}}": req.bundle_id,
        "{{PRODUCT_NAME}}": product,
    }
    for path in dest.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() in {".png", ".jpg", ".ico", ".gz", ".zip"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        orig = text
        for k, v in replacements.items():
            text = text.replace(k, v)
        if text != orig:
            path.write_text(text, encoding="utf-8")
