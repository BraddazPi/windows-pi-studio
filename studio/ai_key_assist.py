"""Guided help for providers that need an API key after account login."""

from __future__ import annotations

from typing import Any

from studio.ai_catalog import provider_spec

# Extra, provider-specific wording on top of the shared 4-step assist.
_KEY_HINTS: dict[str, dict[str, str]] = {
    "anthropic": {
        "placeholder": "sk-ant-…",
        "hint": "Claude Console keys usually start with sk-ant-.",
        "keys_button": "Open Claude Console API keys",
    },
    "openai": {
        "placeholder": "sk-…",
        "hint": "OpenAI Platform keys usually start with sk-.",
        "keys_button": "Open OpenAI API keys",
    },
    "google": {
        "placeholder": "AIza…",
        "hint": "Create a key in Google AI Studio after you sign in with Google.",
        "keys_button": "Open Google AI Studio keys",
    },
    "groq": {
        "placeholder": "gsk_…",
        "hint": "Groq keys usually start with gsk_.",
        "keys_button": "Open Groq API keys",
    },
    "mistral": {
        "placeholder": "Paste Mistral API key",
        "hint": "Create a key under La Plateforme → API keys.",
        "keys_button": "Open Mistral API keys",
    },
    "deepseek": {
        "placeholder": "Paste DeepSeek API key",
        "hint": "Create a key on the DeepSeek platform after sign-in.",
        "keys_button": "Open DeepSeek API keys",
    },
    "xai": {
        "placeholder": "Paste xAI API key",
        "hint": "Create a key in the xAI console after sign-in.",
        "keys_button": "Open xAI console",
    },
    "openrouter": {
        "placeholder": "sk-or-…",
        "hint": "OpenRouter keys usually start with sk-or-.",
        "keys_button": "Open OpenRouter keys",
    },
    "together": {
        "placeholder": "Paste Together API key",
        "hint": "Create a key under Together → Settings → API keys.",
        "keys_button": "Open Together API keys",
    },
    "perplexity": {
        "placeholder": "pplx-…",
        "hint": "Perplexity keys usually start with pplx-.",
        "keys_button": "Open Perplexity API settings",
    },
    "fireworks": {
        "placeholder": "Paste Fireworks API key",
        "hint": "Create a key under Fireworks → Account → API keys.",
        "keys_button": "Open Fireworks API keys",
    },
}


def key_assist_for(provider: str) -> dict[str, Any] | None:
    """Return guided steps for API-key providers, or None if not needed."""
    pid = (provider or "").lower().strip()
    spec = provider_spec(pid)
    if not spec or not spec.get("needs_key"):
        return None
    name = str(spec["label"]).replace("Continue with ", "")
    extra = _KEY_HINTS.get(pid, {})
    keys_url = spec.get("keys_url") or ""
    env_names = list(spec.get("env_keys") or ())
    steps = [
        f"1. Sign in to {name} in the popup (Google, Apple, GitHub, or email).",
        "2. Click “Open API keys page” — we open the exact page for you.",
        "3. Create a key, copy it, then paste it below (or Paste from clipboard).",
        "4. Click Continue — CrossForge verifies the key works.",
    ]
    if env_names:
        steps.append(
            "Tip: if you already exported "
            + " / ".join(env_names)
            + " on this machine, we can detect it automatically."
        )
    return {
        "title": f"Almost done — connect {name}",
        "name": name,
        "steps": steps,
        "steps_text": "\n".join(steps),
        "keys_url": keys_url,
        "login_url": spec.get("login_url") or "",
        "placeholder": extra.get("placeholder", "Paste API key here"),
        "hint": extra.get("hint", f"Paste a {name} API key from their developer console."),
        "keys_button": extra.get("keys_button", f"Open {name} API keys"),
        "env_names": env_names,
    }
