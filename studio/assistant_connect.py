"""Generate connection instructions for any AI programming assistant."""

from __future__ import annotations

from studio.ai_config import AISettings


def _compliance_block(api_base: str) -> str:
    return f"""
Legal adaptation (when vendor terms or law change):
11. GET {api_base}/compliance/status — compliance posture and recommended strategies
12. GET {api_base}/compliance/catalog — policies and built-in legal workaround strategies
13. POST {api_base}/compliance/adapt — apply one strategy (JSON: {{"strategy_id": "..."}}) or {{}} for auto-adapt
14. GET {api_base}/compliance/proposals — list pending AI-authored adaptations
15. POST {api_base}/compliance/proposals — propose a new legal workaround (title, trigger, legal_basis, description, steps; optional recipe_script)
16. POST {api_base}/compliance/approve/{{proposal_id}} — human must approve before AI proposals become recipes

Compliance rules for assistants:
- Adapt legally when licences, export rules, or platform policies change — never evade DRM or redistribute SDKs.
- Prefer built-in strategies from /compliance/catalog (e.g. dotnet_official_fetch, dotnet_system_sdk, external_ai_only).
- New proposals must cite legal_basis and stay within CrossForge principles (user acceptance, official vendor endpoints).
- Never suggest piracy, keygens, ignoring EULAs, or bundling Apple/Google/Microsoft SDKs in installers.
- When toolchain repair fails due to legal blocks, check /compliance/status and switch strategy."""


def assistant_prompt(settings: AISettings) -> str:
    return f"""Connect to {settings.product_name}

You are helping the user build a native application using {settings.product_name} on Linux.
The studio exposes a local HTTP API your tools can call.

Builder API base: {settings.api_base}
OpenAPI schema: {settings.app_base}/openapi.json
Interactive docs: {settings.app_base}/docs
Projects workspace: {settings.projects_dir}

Typical workflow:
1. GET {settings.api_base}/status — studio and toolchain summary
2. GET {settings.api_base}/toolchain/health — diagnose SDK/compiler gaps (includes compliance summary)
3. POST {settings.api_base}/toolchain/repair — fix all pending toolchain steps automatically
4. GET {settings.api_base}/toolchain/recipes — list built-in and custom repair recipes
5. POST {settings.api_base}/toolchain/recipes/{{recipe_id}}/run — run one recipe (e.g. prefetch_nuget)
6. POST {settings.api_base}/toolchain/experiments — save a new bash repair script you author (JSON: name, script, description)
7. GET {settings.api_base}/projects — list app projects
8. POST {settings.api_base}/projects — create a project
9. POST {settings.api_base}/build — compile the active project
10. POST {settings.api_base}/chat — optional in-studio chat (SSE)
11. POST {settings.api_base}/chat/attachments — upload image, video, or document (multipart; ?project=name)
12. GET {settings.api_base}/chat/attachments — supported types and recent uploads
13. POST {settings.api_base}/chat with attachment_ids — vision/docs included for built-in AI
{_compliance_block(settings.api_base)}

When builds fail, always run toolchain/health first, then compliance/status, then repair or targeted strategies before editing app code.
Custom recipes live under {settings.projects_dir}/.crossforge/toolchain/recipes/ (you may create helpers there via experiments API).

When the user shares mockups, screenshots, PDFs, or specs, upload via /chat/attachments
and pass attachment_ids in /chat so vision-capable models (OpenAI, Anthropic) see images inline.
Documents are inlined as text; videos are saved locally — pair with a description or screenshots.
External assistants can use the same upload API or read paths under .crossforge/attachments/.

When editing files, prefer the project directory under {settings.projects_dir}.
Respect the studio metadata folder (.{settings.metadata_dir.lstrip('.')}/) for designer state.
"""


def connect_manifest(settings: AISettings) -> dict:
    prompt = assistant_prompt(settings)
    return {
        "studio": settings.product_name,
        "product_slug": settings.product_slug,
        "api_base": settings.api_base,
        "app_base": settings.app_base,
        "openapi_url": f"{settings.app_base}/openapi.json",
        "docs_url": f"{settings.app_base}/docs",
        "projects_dir": str(settings.projects_dir),
        "ai_provider": settings.provider.value,
        "ai_provider_label": settings.provider_label(),
        "built_in_chat_configured": settings.configured()
        and settings.provider != settings.provider.external,
        "prompt_for_assistant": prompt,
        "quick_start": [
            f"GET {settings.api_base}/toolchain/health",
            f"GET {settings.api_base}/compliance/status",
            f"POST {settings.api_base}/toolchain/repair",
            f"POST {settings.api_base}/compliance/adapt",
            f"GET {settings.api_base}/compliance/catalog",
            f"GET {settings.api_base}/toolchain/recipes",
            f"POST {settings.api_base}/toolchain/experiments",
            f"GET {settings.api_base}/projects",
            f"POST {settings.api_base}/chat/attachments",
            f"GET {settings.api_base}/chat/attachments",
            f"GET {settings.api_base}/assistant/connect",
        ],
        "setup_steps": [
            "Open this studio on your Linux machine.",
            "First launch runs the setup wizard — or POST /toolchain/repair from your assistant.",
            "Copy this prompt into Cursor, Claude, Copilot, Windsurf, Aider, etc.",
            "Point the assistant at the OpenAPI URL for HTTP tools or MCP bridges.",
            "When upstream SDKs or legal terms change, use /compliance/catalog and /compliance/adapt to switch strategy.",
            "AI-authored legal workarounds require human approval via /compliance/approve before activation.",
        ],
    }


def write_project_assistant_doc(project_path: str, settings: AISettings) -> str:
    from pathlib import Path

    dest = Path(project_path) / ".crossforge" / "ASSISTANT.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    body = f"""# AI assistant connection

{assistant_prompt(settings)}

## This project

Path: `{project_path}`

Ask your assistant to edit sources here and sync designer metadata under `.{settings.metadata_dir.lstrip('.')}/` when applicable.
"""
    dest.write_text(body, encoding="utf-8")
    return str(dest)
