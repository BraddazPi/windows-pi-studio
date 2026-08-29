"""Chat attachments — images, documents, and reference files for AI assistants."""

from __future__ import annotations

import base64
import json
import mimetypes
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from studio.config import SETTINGS

MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_ATTACHMENTS_PER_MESSAGE = 8
MAX_DOCUMENT_CHARS = 48_000

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov", ".mkv"}
DOCUMENT_EXTENSIONS = {
    ".txt",
    ".md",
    ".markdown",
    ".json",
    ".csv",
    ".xml",
    ".html",
    ".htm",
    ".pdf",
    ".yaml",
    ".yml",
    ".swift",
    ".cs",
    ".kt",
    ".kts",
    ".java",
    ".py",
    ".rs",
    ".go",
    ".tsx",
    ".jsx",
    ".css",
    ".axaml",
    ".xaml",
    ".svg",
}


@dataclass(frozen=True)
class Attachment:
    attachment_id: str
    name: str
    kind: str  # image | video | document
    mime: str
    size: int
    path: str
    project_path: str | None


def _workspace_attachments_dir(project_cwd: str | None) -> Path:
    if project_cwd:
        base = Path(project_cwd).expanduser().resolve() / ".crossforge" / "attachments"
    else:
        base = SETTINGS.projects_dir / ".crossforge" / "attachments"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _guess_kind(name: str, mime: str) -> str:
    ext = Path(name).suffix.lower()
    if ext in IMAGE_EXTENSIONS or mime.startswith("image/"):
        return "image"
    if ext in VIDEO_EXTENSIONS or mime.startswith("video/"):
        return "video"
    return "document"


def _safe_filename(name: str) -> str:
    base = Path(name).name
    base = re.sub(r"[^\w.\-+ ]", "_", base).strip("._") or "upload"
    return base[:120]


def save_upload_bytes(
    *,
    data: bytes,
    filename: str,
    mime: str | None = None,
    project_cwd: str | None = None,
) -> dict[str, Any]:
    if len(data) > MAX_FILE_BYTES:
        return {
            "status": "error",
            "output": f"File too large (max {MAX_FILE_BYTES // (1024 * 1024)} MB).",
        }
    mime = mime or mimetypes.guess_type(filename)[0] or "application/octet-stream"
    kind = _guess_kind(filename, mime)
    aid = uuid.uuid4().hex[:16]
    root = _workspace_attachments_dir(project_cwd)
    dest_dir = root / aid
    dest_dir.mkdir(parents=True, exist_ok=True)
    safe = _safe_filename(filename)
    dest = dest_dir / safe
    dest.write_bytes(data)
    meta = {
        "id": aid,
        "name": safe,
        "kind": kind,
        "mime": mime,
        "size": len(data),
        "path": str(dest),
        "project_path": project_cwd,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    (dest_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return {"status": "ok", "attachment": meta}


def save_upload_path(*, path: str | Path, project_cwd: str | None = None) -> dict[str, Any]:
    src = Path(path).expanduser().resolve()
    if not src.is_file():
        return {"status": "error", "output": f"Not a file: {src}"}
    return save_upload_bytes(
        data=src.read_bytes(),
        filename=src.name,
        mime=mimetypes.guess_type(src.name)[0],
        project_cwd=project_cwd,
    )


def load_attachment(attachment_id: str, project_cwd: str | None = None) -> Attachment | None:
    root = _workspace_attachments_dir(project_cwd)
    meta_path = root / attachment_id / "meta.json"
    if not meta_path.is_file():
        return None
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    path = Path(meta["path"])
    if not path.is_file():
        return None
    return Attachment(
        attachment_id=meta["id"],
        name=meta["name"],
        kind=meta["kind"],
        mime=meta["mime"],
        size=int(meta["size"]),
        path=str(path),
        project_path=meta.get("project_path"),
    )


def list_attachments(project_cwd: str | None = None, *, limit: int = 40) -> list[dict]:
    root = _workspace_attachments_dir(project_cwd)
    out: list[dict] = []
    for meta_path in sorted(root.glob("*/meta.json"), reverse=True):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            out.append(
                {
                    "id": meta["id"],
                    "name": meta["name"],
                    "kind": meta["kind"],
                    "mime": meta["mime"],
                    "size": meta["size"],
                    "created_at": meta.get("created_at"),
                }
            )
        except (OSError, json.JSONDecodeError, KeyError):
            continue
        if len(out) >= limit:
            break
    return out


def _read_document_text(path: Path, mime: str) -> str:
    if path.suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader  # type: ignore[import-untyped]

            reader = PdfReader(str(path))
            parts = []
            for page in reader.pages[:40]:
                parts.append(page.extract_text() or "")
            text = "\n".join(parts).strip()
            if text:
                return text[:MAX_DOCUMENT_CHARS]
        except Exception:  # noqa: BLE001
            pass
        return (
            f"[PDF document: {path.name} — text extraction unavailable. "
            f"Path on disk: {path}. Ask the user to paste key excerpts if needed.]"
        )
    try:
        raw = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raw = path.read_text(encoding="latin-1", errors="replace")
    return raw[:MAX_DOCUMENT_CHARS]


def _image_data_url(path: Path, mime: str) -> str:
    b64 = base64.standard_b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def enrich_message_with_attachments(
    message: str,
    attachment_ids: list[str],
    project_cwd: str | None,
) -> tuple[str, list[Attachment], dict[str, Any]]:
    """Load attachments and build provider hints."""
    attachments: list[Attachment] = []
    for aid in attachment_ids[:MAX_ATTACHMENTS_PER_MESSAGE]:
        att = load_attachment(aid, project_cwd)
        if att:
            attachments.append(att)
    hints = {
        "image_count": sum(1 for a in attachments if a.kind == "image"),
        "video_count": sum(1 for a in attachments if a.kind == "video"),
        "document_count": sum(1 for a in attachments if a.kind == "document"),
    }
    return message, attachments, hints


def build_openai_user_content(message: str, attachments: list[Attachment]) -> str | list[dict]:
    parts: list[dict] = [{"type": "text", "text": message}]
    for att in attachments:
        path = Path(att.path)
        if att.kind == "image":
            parts.append(
                {
                    "type": "image_url",
                    "image_url": {"url": _image_data_url(path, att.mime)},
                }
            )
        elif att.kind == "video":
            parts.append(
                {
                    "type": "text",
                    "text": (
                        f"\n[Attached video: {att.name} — saved at {att.path}. "
                        "Vision models cannot watch video directly; infer from the user's "
                        "description or ask for screenshot frames as images.]"
                    ),
                }
            )
        else:
            doc = _read_document_text(path, att.mime)
            parts.append(
                {
                    "type": "text",
                    "text": f"\n--- Document: {att.name} ---\n{doc}\n--- end ---\n",
                }
            )
    return parts if len(parts) > 1 else message


def build_anthropic_user_content(message: str, attachments: list[Attachment]) -> str | list[dict]:
    parts: list[dict] = [{"type": "text", "text": message}]
    for att in attachments:
        path = Path(att.path)
        if att.kind == "image":
            parts.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": att.mime,
                        "data": base64.standard_b64encode(path.read_bytes()).decode("ascii"),
                    },
                }
            )
        elif att.kind == "video":
            parts.append(
                {
                    "type": "text",
                    "text": (
                        f"\n[Attached video: {att.name} at {att.path}. "
                        "Use the user's description; suggest screenshot images for visual detail.]"
                    ),
                }
            )
        else:
            doc = _read_document_text(path, att.mime)
            parts.append({"type": "text", "text": f"\n--- Document: {att.name} ---\n{doc}\n--- end ---\n"})
    return parts if len(parts) > 1 else message


def build_cursor_message(message: str, attachments: list[Attachment]) -> str:
    if not attachments:
        return message
    lines = [message, "", "The user attached the following files (on disk):"]
    for att in attachments:
        if att.kind == "image":
            lines.append(f"- Image: {att.name} → {att.path}")
        elif att.kind == "video":
            lines.append(f"- Video: {att.name} → {att.path}")
        else:
            lines.append(f"- Document: {att.name} → {att.path}")
            if att.kind == "document":
                snippet = _read_document_text(Path(att.path), att.mime)
                if snippet and not snippet.startswith("[PDF"):
                    lines.append(f"  Content preview:\n{snippet[:8000]}")
    lines.append("Use these files to match the user's visual or product vision.")
    return "\n".join(lines)


def build_ollama_user_content(message: str, attachments: list[Attachment]) -> str:
    """Ollama vision models accept images in some APIs; default to text enrichment."""
    if not attachments:
        return message
    extra = []
    for att in attachments:
        path = Path(att.path)
        if att.kind == "image":
            extra.append(f"[Image attached: {att.name} at {att.path}]")
        elif att.kind == "video":
            extra.append(f"[Video attached: {att.name} at {att.path}]")
        else:
            extra.append(f"--- {att.name} ---\n{_read_document_text(path, att.mime)}")
    return message + "\n\n" + "\n".join(extra)


def attachment_catalog_for_api(project_cwd: str | None = None) -> dict:
    return {
        "max_file_bytes": MAX_FILE_BYTES,
        "max_per_message": MAX_ATTACHMENTS_PER_MESSAGE,
        "supported": {
            "images": sorted(IMAGE_EXTENSIONS),
            "videos": sorted(VIDEO_EXTENSIONS),
            "documents": sorted(DOCUMENT_EXTENSIONS),
        },
        "storage_dir": str(_workspace_attachments_dir(project_cwd)),
        "recent": list_attachments(project_cwd),
        "notes": [
            "Images are sent to vision-capable models (OpenAI, Anthropic) as inline content.",
            "Documents are inlined as text; PDFs use text extraction when pypdf is installed.",
            "Videos are saved locally; include a description or add screenshot images for vision.",
            "External assistants: POST /api/chat/attachments then reference attachment ids in POST /api/chat.",
        ],
    }
