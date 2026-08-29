"""Multi-provider streaming chat backends."""

from __future__ import annotations

import json
from typing import Any, AsyncIterator

import httpx

from studio.ai_catalog import AGENT_IDS
from studio.ai_config import AIProvider, AISettings
from studio.ai_attachments import (
    Attachment,
    build_anthropic_user_content,
    build_cursor_message,
    build_ollama_user_content,
    build_openai_user_content,
    enrich_message_with_attachments,
)


async def stream_chat(
    settings: AISettings,
    message: str,
    project_cwd: str | None,
    system_hint: str,
    *,
    attachment_ids: list[str] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    if settings.provider.value in AGENT_IDS or settings.provider == AIProvider.external:
        name = settings.provider_label()
        yield {
            "type": "error",
            "text": (
                f"{name} is connected as an external coding assistant. "
                "Copy the AI Connect prompt and paste it into that app — built-in chat stays off."
            ),
            "status": "external_mode",
        }
        return

    message, attachments, _hints = enrich_message_with_attachments(
        message, attachment_ids or [], project_cwd
    )

    if settings.provider == AIProvider.cursor:
        async for ev in _stream_cursor(settings, message, project_cwd, system_hint, attachments):
            yield ev
        return

    if settings.provider == AIProvider.anthropic:
        async for ev in _stream_anthropic(settings, message, system_hint, attachments):
            yield ev
        return

    if settings.provider == AIProvider.ollama:
        async for ev in _stream_ollama(settings, message, system_hint, attachments):
            yield ev
        return

    async for ev in _stream_openai_compatible(settings, message, system_hint, attachments):
        yield ev


async def _stream_cursor(
    settings: AISettings,
    message: str,
    project_cwd: str | None,
    system_hint: str,
    attachments: list[Attachment],
) -> AsyncIterator[dict[str, Any]]:
    if not settings.api_key:
        yield {
            "type": "error",
            "text": "Set CURSOR_API_KEY or WPS_AI_API_KEY in Settings → AI Assistant.",
            "status": "error",
        }
        return
    try:
        from cursor_sdk import AsyncClient, LocalAgentOptions
    except ImportError:
        yield {"type": "error", "text": "cursor-sdk not installed.", "status": "error"}
        return

    cwd = project_cwd or str(settings.projects_dir)
    yield {"type": "status", "text": "Connecting to Cursor…", "status": "starting"}
    client = await AsyncClient.launch_bridge(workspace=str(settings.projects_dir))
    agent = await client.agents.create(
        model=settings.model,
        api_key=settings.api_key,
        name=settings.product_name,
        local=LocalAgentOptions(cwd=cwd),
    )
    run = await agent.send(f"{system_hint}\n\nUser request:\n{build_cursor_message(message, attachments)}")
    yield {"type": "status", "text": "Agent running", "status": "running"}
    async for message_event in run.messages():
        payload = _normalize_cursor_message(message_event)
        if payload:
            yield payload
    result = await run.wait()
    if result and getattr(result, "status", None):
        yield {"type": "done", "text": "", "status": str(result.status)}
    await client.aclose()


async def _stream_openai_compatible(
    settings: AISettings,
    message: str,
    system_hint: str,
    attachments: list[Attachment],
) -> AsyncIterator[dict[str, Any]]:
    if not settings.api_key and "openai.com" in settings.base_url:
        yield {
            "type": "error",
            "text": "Set your API key in Settings → AI Assistant.",
            "status": "error",
        }
        return
    url = f"{settings.base_url}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if settings.api_key:
        headers["Authorization"] = f"Bearer {settings.api_key}"
    user_content = build_openai_user_content(message, attachments)
    payload = {
        "model": settings.model,
        "stream": True,
        "messages": [
            {"role": "system", "content": system_hint},
            {"role": "user", "content": user_content},
        ],
    }
    yield {"type": "status", "text": f"Calling {settings.provider_label()}…", "status": "running"}
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream("POST", url, headers=headers, json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    chunk = line[5:].strip()
                    if chunk == "[DONE]":
                        break
                    data = json.loads(chunk)
                    delta = data.get("choices", [{}])[0].get("delta", {})
                    text = delta.get("content") or ""
                    if text:
                        yield {"type": "assistant", "text": text}
        yield {"type": "done", "text": "", "status": "finished"}
    except httpx.HTTPError as exc:
        yield {"type": "error", "text": str(exc), "status": "error"}


async def _stream_anthropic(
    settings: AISettings,
    message: str,
    system_hint: str,
    attachments: list[Attachment],
) -> AsyncIterator[dict[str, Any]]:
    if not settings.api_key:
        yield {"type": "error", "text": "Set Anthropic API key in Settings.", "status": "error"}
        return
    url = f"{settings.base_url.rstrip('/')}/v1/messages"
    headers = {
        "x-api-key": settings.api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    user_content = build_anthropic_user_content(message, attachments)
    payload = {
        "model": settings.model or "claude-sonnet-4-20250514",
        "max_tokens": 4096,
        "system": system_hint,
        "messages": [{"role": "user", "content": user_content}],
        "stream": True,
    }
    yield {"type": "status", "text": "Calling Anthropic…", "status": "running"}
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream("POST", url, headers=headers, json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = json.loads(line[5:].strip())
                    if data.get("type") == "content_block_delta":
                        text = data.get("delta", {}).get("text") or ""
                        if text:
                            yield {"type": "assistant", "text": text}
        yield {"type": "done", "text": "", "status": "finished"}
    except httpx.HTTPError as exc:
        yield {"type": "error", "text": str(exc), "status": "error"}


async def _stream_ollama(
    settings: AISettings,
    message: str,
    system_hint: str,
    attachments: list[Attachment],
) -> AsyncIterator[dict[str, Any]]:
    url = f"{settings.base_url.rstrip('/')}/api/chat"
    enriched = build_ollama_user_content(message, attachments)
    payload = {
        "model": settings.model or "llama3.2",
        "stream": True,
        "messages": [
            {"role": "system", "content": system_hint},
            {"role": "user", "content": enriched},
        ],
    }
    yield {"type": "status", "text": "Calling Ollama…", "status": "running"}
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream("POST", url, json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    text = data.get("message", {}).get("content") or ""
                    if text:
                        yield {"type": "assistant", "text": text}
        yield {"type": "done", "text": "", "status": "finished"}
    except httpx.HTTPError as exc:
        yield {"type": "error", "text": str(exc), "status": "error"}


def _normalize_cursor_message(message_event: Any) -> dict[str, Any] | None:
    etype = getattr(message_event, "type", None)
    if etype is None and isinstance(message_event, dict):
        etype = message_event.get("type")
        message = message_event.get("message", {})
        content = message.get("content", []) if isinstance(message, dict) else []
    else:
        message = getattr(message_event, "message", None)
        content = getattr(message, "content", []) if message is not None else []
    if etype == "assistant":
        chunks: list[str] = []
        for block in content or []:
            btype = getattr(block, "type", None) or (
                block.get("type") if isinstance(block, dict) else None
            )
            if btype == "text":
                text = getattr(block, "text", None) or (
                    block.get("text") if isinstance(block, dict) else ""
                )
                if text:
                    chunks.append(str(text))
        if chunks:
            return {"type": "assistant", "text": "".join(chunks)}
    return None
