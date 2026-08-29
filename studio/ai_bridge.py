"""Unified AI bridge — any assistant via HTTP API or built-in providers."""

from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator

from studio.ai_config import AIProvider, AISettings, load_ai_settings
from studio.ai_providers import stream_chat as provider_stream
from studio.product import PRODUCT_NAME, PRODUCT_SLUG

_agents: dict[str, Any] = {}
_client: Any | None = None
_lock = asyncio.Lock()


def _settings() -> AISettings:
    return load_ai_settings(
        product_name=PRODUCT_NAME,
        product_slug=PRODUCT_SLUG,
        metadata_dir="wps",
        default_model="gpt-4o-mini",
    )


def ai_configured() -> bool:
    return _settings().configured()


def cursor_configured() -> bool:
    """Backward-compatible alias."""
    s = _settings()
    return s.provider == AIProvider.cursor and s.configured()


def system_hint(settings: AISettings | None = None) -> str:
    s = settings or _settings()
    return (
        f"You are the in-app coding agent for {s.product_name}. "
        "Help the user build native Windows apps with Avalonia and Fluent Design "
        "(Mica, NavigationView, Win11-style chrome). "
        "Prefer editing files under the active project. "
        "When changing screens, update AXAML/C# and .wps/gui.json when present."
    )


async def close_client() -> None:
    global _client
    async with _lock:
        _agents.clear()
        if _client is not None:
            aclose = getattr(_client, "aclose", None)
            if aclose:
                await aclose()
            _client = None


async def stream_chat(
    message: str,
    project_cwd: str | None,
    *,
    attachment_ids: list[str] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    from studio.licensing.gate import ensure_premium

    try:
        await ensure_premium("ai_assistant_connect")
    except Exception as exc:  # noqa: BLE001
        from studio.licensing.models import LicenseError

        if isinstance(exc, LicenseError):
            yield {"type": "error", "text": str(exc)}
            return
        raise

    settings = _settings()
    if not settings.configured() and settings.provider != AIProvider.external:
        yield {
            "type": "error",
            "text": (
                "AI assistant not configured. Open Settings → AI Assistant, or copy the "
                "connection prompt from the AI Connect page to your external tool."
            ),
            "status": "error",
        }
        return
    async for event in provider_stream(
        settings, message, project_cwd, system_hint(settings), attachment_ids=attachment_ids
    ):
        yield event
