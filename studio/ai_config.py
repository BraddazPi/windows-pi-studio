"""AI assistant configuration — provider-agnostic, not locked to Cursor."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from studio.ai_catalog import AGENT_IDS, LOCAL_IDS, default_base_urls, provider_spec
from studio.config import ROOT, SETTINGS
from studio.app_paths import ai_env_path


class AIProvider(str, Enum):
    external = "external"
    cursor = "cursor"
    openai = "openai"
    anthropic = "anthropic"
    google = "google"
    groq = "groq"
    mistral = "mistral"
    deepseek = "deepseek"
    xai = "xai"
    openrouter = "openrouter"
    together = "together"
    perplexity = "perplexity"
    fireworks = "fireworks"
    ollama = "ollama"
    lmstudio = "lmstudio"
    copilot = "copilot"
    windsurf = "windsurf"
    continue_dev = "continue"
    aider = "aider"
    cody = "cody"
    tabnine = "tabnine"
    amazonq = "amazonq"


def _env(name: str, default: str = "") -> str:
    val = os.environ.get(name, "").strip()
    if val:
        return val
    return os.environ.get(f"CROSSFORGE_{name.removeprefix('WPS_').removeprefix('APS_').removeprefix('PAS_')}", default).strip()


def _settings_prefix() -> str:
    """Detect studio env prefix from SETTINGS fields."""
    if hasattr(SETTINGS, "default_rid"):
        return "WPS"
    if hasattr(SETTINGS, "macos_deployment_target"):
        return "APS"
    return "PAS"


@dataclass(frozen=True)
class AISettings:
    provider: AIProvider
    api_key: str
    base_url: str
    model: str
    host: str
    port: int
    projects_dir: Path
    product_name: str
    product_slug: str
    metadata_dir: str  # .wps | .aps | .pas

    @property
    def api_base(self) -> str:
        return f"http://{self.host}:{self.port}/api"

    @property
    def app_base(self) -> str:
        return f"http://{self.host}:{self.port}"

    def configured(self) -> bool:
        pid = self.provider.value
        if pid in AGENT_IDS or pid == "external":
            return True
        if pid in LOCAL_IDS:
            return bool(self.model or self.base_url)
        if self.provider == AIProvider.cursor:
            return bool(self.api_key or os.environ.get("CURSOR_API_KEY"))
        return bool(self.api_key)

    def provider_label(self) -> str:
        spec = provider_spec(self.provider.value)
        if spec:
            return spec["label"].replace("Continue with ", "")
        return self.provider.value


def load_ai_settings(
    *,
    product_name: str,
    product_slug: str,
    metadata_dir: str,
    default_model: str,
) -> AISettings:
    prefix = _settings_prefix()
    raw = _env(f"{prefix}_AI_PROVIDER", _env("AI_PROVIDER", "openai")).lower()
    try:
        provider = AIProvider(raw)
    except ValueError:
        provider = AIProvider.openai if raw != "openai_compatible" else AIProvider.openai
    if raw in {"openai_compatible", "compatible", "litellm"}:
        provider = AIProvider.openai

    api_key = _env(f"{prefix}_AI_API_KEY", _env("AI_API_KEY", ""))
    if not api_key and provider == AIProvider.cursor:
        api_key = os.environ.get("CURSOR_API_KEY", "") or (SETTINGS.cursor_api_key or "")

    base_url = _env(
        f"{prefix}_AI_BASE_URL",
        _env(
            "AI_BASE_URL",
            default_base_urls().get(provider.value, ""),
        ),
    )
    model = _env(f"{prefix}_AI_MODEL", _env("AI_MODEL", default_model or SETTINGS.default_model))

    return AISettings(
        provider=provider,
        api_key=api_key,
        base_url=base_url.rstrip("/"),
        model=model,
        host=SETTINGS.host,
        port=SETTINGS.port,
        projects_dir=SETTINGS.projects_dir,
        product_name=product_name,
        product_slug=product_slug,
        metadata_dir=metadata_dir,
    )


def save_ai_settings_to_env(settings: AISettings) -> None:
    """Persist AI provider settings into a writable env file."""
    prefix = _settings_prefix()
    env_path = ai_env_path()
    env_path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    if env_path.is_file():
        lines = env_path.read_text(encoding="utf-8").splitlines()
    legacy = ROOT / ".env"
    if not lines and legacy.is_file():
        try:
            lines = legacy.read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
    keys = {
        f"{prefix}_AI_PROVIDER": settings.provider.value,
        f"{prefix}_AI_API_KEY": settings.api_key,
        f"{prefix}_AI_BASE_URL": settings.base_url,
        f"{prefix}_AI_MODEL": settings.model,
    }
    if settings.provider == AIProvider.cursor and settings.api_key:
        keys["CURSOR_API_KEY"] = settings.api_key

    def set_key(k: str, v: str) -> None:
        nonlocal lines
        pat = re.compile(rf"^{re.escape(k)}=")
        replaced = False
        out: list[str] = []
        for line in lines:
            if pat.match(line):
                out.append(f"{k}={v}")
                replaced = True
            else:
                out.append(line)
        if not replaced:
            out.append(f"{k}={v}")
        lines = out

    for k, v in keys.items():
        set_key(k, v)
    env_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    for k, v in keys.items():
        os.environ[k] = v
