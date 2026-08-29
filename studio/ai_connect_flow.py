"""Frictionless AI assistant connection — provider catalog, probe, validate, save."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from studio.ai_catalog import (
    AGENT_IDS,
    OPENAI_COMPAT_IDS,
    connect_urls,
    default_base_urls,
    default_models,
    provider_buttons,
    provider_spec,
)
from studio.ai_config import AIProvider, AISettings, load_ai_settings, save_ai_settings_to_env
from studio.ai_oauth import existing_key_for, poll_browser_login, start_browser_login

CONNECT_URLS: dict[str, str] = connect_urls()
DEFAULT_BASE_URLS: dict[str, str] = default_base_urls()
DEFAULT_MODELS: dict[str, str] = default_models()
PROVIDER_BUTTONS: list[dict[str, Any]] = provider_buttons()


def connect_catalog(settings: AISettings) -> dict[str, Any]:
    active = settings.provider.value
    return {
        "active_provider": active,
        "configured": settings.configured(),
        "provider_label": settings.provider_label(),
        "providers": [
            {
                **btn,
                "connected": active == btn["id"] and settings.configured(),
                "signup_url": CONNECT_URLS.get(btn["id"], ""),
                "default_base_url": DEFAULT_BASE_URLS.get(btn["id"], ""),
                "default_model": DEFAULT_MODELS.get(btn["id"], ""),
                "browser_login": bool(btn.get("browser_login")),
                "auto_complete": bool(btn.get("auto_complete")),
            }
            for btn in PROVIDER_BUTTONS
        ],
        "subtitle": (
            "You'll get smarter responses and can upload files, images, and more."
        ),
    }


async def discover_ollama(base_url: str = "http://127.0.0.1:11434") -> dict[str, Any]:
    url = base_url.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(f"{url}/api/tags")
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "error",
            "output": (
                f"Ollama not detected at {url}. Install from ollama.com, run `ollama serve`, "
                f"then try again. ({exc})"
            ),
        }
    models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
    if not models:
        return {
            "status": "error",
            "output": "Ollama is running but no models are installed. Run `ollama pull llama3.2`.",
        }
    return {
        "status": "ok",
        "base_url": url,
        "models": models,
        "default_model": models[0],
    }


async def discover_lmstudio(base_url: str = "http://127.0.0.1:1234/v1") -> dict[str, Any]:
    url = base_url.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(f"{url}/models")
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "error",
            "output": (
                f"LM Studio not detected at {url}. Start the local server in LM Studio, "
                f"then try again. ({exc})"
            ),
        }
    models = [m.get("id", "") for m in data.get("data", []) if m.get("id")]
    pick = models[0] if models else "local-model"
    return {"status": "ok", "base_url": url, "models": models, "default_model": pick}


async def validate_connection(
    provider: str,
    *,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
) -> dict[str, Any]:
    pid = provider.lower().strip()
    spec = provider_spec(pid) or {}
    if pid in AGENT_IDS or pid == "external":
        label = (spec.get("label") or pid).replace("Continue with ", "")
        return {
            "status": "ok",
            "message": f"{label} is ready. Copy the AI Connect prompt into that assistant.",
        }
    if pid == "ollama":
        discovered = await discover_ollama(base_url or DEFAULT_BASE_URLS["ollama"])
        if discovered.get("status") != "ok":
            return discovered
        pick = model or discovered["default_model"]
        if discovered.get("models") and pick not in discovered["models"]:
            pick = discovered["default_model"]
        return {
            "status": "ok",
            "base_url": discovered["base_url"],
            "model": pick,
            "message": f"Connected to Ollama ({pick}).",
        }
    if pid == "lmstudio":
        discovered = await discover_lmstudio(base_url or DEFAULT_BASE_URLS["lmstudio"])
        if discovered.get("status") != "ok":
            return discovered
        pick = model or discovered["default_model"]
        return {
            "status": "ok",
            "base_url": discovered["base_url"],
            "model": pick,
            "message": f"Connected to LM Studio ({pick}).",
        }

    key = api_key.strip() or existing_key_for(pid)
    base = (base_url or DEFAULT_BASE_URLS.get(pid, "")).rstrip("/")
    pick = model or DEFAULT_MODELS.get(pid, "")

    if spec.get("needs_key") and not key:
        assist = None
        try:
            from studio.ai_key_assist import key_assist_for

            assist = key_assist_for(pid)
        except Exception:  # noqa: BLE001
            assist = None
        tip = ""
        if assist and assist.get("keys_url"):
            tip = f" Open {assist['keys_url']} to create one."
        return {
            "status": "error",
            "output": (
                "Sign in finished — paste the API key from their developer console to complete."
                + tip
            ),
        }

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            if pid == "anthropic":
                resp = await client.post(
                    f"{base}/v1/messages",
                    headers={
                        "x-api-key": key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={
                        "model": pick,
                        "max_tokens": 1,
                        "messages": [{"role": "user", "content": "ping"}],
                    },
                )
                if resp.status_code not in {200, 400}:
                    resp.raise_for_status()
            elif pid == "cursor":
                if not key:
                    return {"status": "error", "output": "Sign in to Cursor first, or paste an API key."}
                try:
                    from cursor_sdk import AsyncClient  # type: ignore[import-untyped]
                except ImportError:
                    return {"status": "ok", "message": "Signed in to Cursor.", "model": pick}
                client_sync = AsyncClient(api_key=key)
                aclose = getattr(client_sync, "aclose", None)
                if aclose:
                    await aclose()
            elif pid in OPENAI_COMPAT_IDS or pid in {"openai", "google"}:
                resp = await client.get(
                    f"{base}/models",
                    headers={"Authorization": f"Bearer {key}"},
                )
                resp.raise_for_status()
            else:
                return {"status": "error", "output": f"Unknown provider: {provider}"}
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "error",
            "output": f"Could not verify credentials: {exc}",
        }

    return {
        "status": "ok",
        "base_url": base,
        "model": pick,
        "message": f"Connected to {spec.get('label', provider).replace('Continue with ', '')}.",
    }


def complete_connection(
    *,
    product_name: str,
    product_slug: str,
    metadata_dir: str,
    default_model: str,
    provider: str,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
) -> dict[str, Any]:
    current = load_ai_settings(
        product_name=product_name,
        product_slug=product_slug,
        metadata_dir=metadata_dir,
        default_model=default_model,
    )
    pid = provider.lower().strip()
    try:
        prov = AIProvider(pid)
    except ValueError as exc:
        return {"status": "error", "output": str(exc)}

    updated = AISettings(
        provider=prov,
        api_key=api_key.strip(),
        base_url=(base_url or DEFAULT_BASE_URLS.get(pid, current.base_url)).rstrip("/"),
        model=model or DEFAULT_MODELS.get(pid, current.model),
        host=current.host,
        port=current.port,
        projects_dir=current.projects_dir,
        product_name=product_name,
        product_slug=product_slug,
        metadata_dir=metadata_dir,
    )
    save_ai_settings_to_env(updated)
    return {
        "status": "ok",
        "configured": updated.configured(),
        "provider": updated.provider.value,
        "provider_label": updated.provider_label(),
    }


async def validate_and_complete(
    *,
    product_name: str,
    product_slug: str,
    metadata_dir: str,
    default_model: str,
    provider: str,
    api_key: str = "",
    base_url: str = "",
    model: str = "",
) -> dict[str, Any]:
    check = await validate_connection(
        provider, api_key=api_key, base_url=base_url, model=model
    )
    if check.get("status") != "ok":
        return check
    saved = complete_connection(
        product_name=product_name,
        product_slug=product_slug,
        metadata_dir=metadata_dir,
        default_model=default_model,
        provider=provider,
        api_key=api_key,
        base_url=check.get("base_url", base_url),
        model=check.get("model", model),
    )
    saved["message"] = check.get("message", "Connected.")
    return saved


async def start_provider_login(provider: str, *, open_browser: bool = False) -> dict[str, Any]:
    return start_browser_login(provider, open_browser=open_browser)


async def finish_cursor_login(
    *,
    product_name: str,
    product_slug: str,
    metadata_dir: str,
    default_model: str,
    session_id: str,
) -> dict[str, Any]:
    polled = await poll_browser_login(session_id)
    if polled.get("status") != "ok":
        return polled
    return await validate_and_complete(
        product_name=product_name,
        product_slug=product_slug,
        metadata_dir=metadata_dir,
        default_model=default_model,
        provider="cursor",
        api_key=str(polled.get("api_key") or ""),
        model=DEFAULT_MODELS["cursor"],
    )


def validate_connection_sync(**kwargs: Any) -> dict[str, Any]:
    return asyncio.run(validate_connection(**kwargs))


def validate_and_complete_sync(**kwargs: Any) -> dict[str, Any]:
    return asyncio.run(validate_and_complete(**kwargs))
