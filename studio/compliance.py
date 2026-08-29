"""CrossForge Windows Builder — compliance catalog and legal adaptation."""

from __future__ import annotations

import os
from pathlib import Path

from studio.build_service import _dotnet
from studio.compliance_core import (
    ComplianceStrategy,
    adapt_strategy,
    approve_proposal,
    build_catalog,
    compliance_status,
    list_proposals,
    save_proposal,
)
from studio.config import ROOT, SETTINGS
from studio.toolchain_health import registry, repair_toolchain, run_recipe


def _strategies() -> dict[str, ComplianceStrategy]:
    return {s.strategy_id: s for s in _strategy_list()}


def _strategy_list() -> list[ComplianceStrategy]:
    return [
        ComplianceStrategy(
            strategy_id="dotnet_official_fetch",
            title="Official .NET via Microsoft packages feed",
            trigger="Default when .NET SDK missing; complies with Microsoft redistribution terms for SDK install on user machine.",
            legal_basis="Microsoft .NET SDK is installed per-user from packages.microsoft.com; not bundled in CrossForge installer.",
            description="Run the studio dotnet install script into toolchain/dotnet.",
            recipe_ids=("dotnet_install",),
            user_actions=("Click Set up automatically or approve network access.",),
        ),
        ComplianceStrategy(
            strategy_id="dotnet_system_sdk",
            title="Use system-installed .NET SDK",
            trigger="Corporate policy blocks studio-managed SDK download.",
            legal_basis="User-provided toolchain; CrossForge does not redistribute SDK bits.",
            description="Point DOTNET_ROOT at an SDK the user installed via their distro or Microsoft package manager.",
            recipe_ids=(),
            user_actions=(
                "Install .NET 8+ SDK using your organisation-approved channel.",
                "Set DOTNET_ROOT in .env to that SDK path and restart the studio.",
            ),
            env_hints=("DOTNET_ROOT=/usr/lib/dotnet", "WPS_AUTO_INSTALL_DOTNET=0"),
        ),
        ComplianceStrategy(
            strategy_id="avalonia_cross_stack",
            title="Avalonia/Fluent instead of WinUI",
            trigger="WinUI/Windows App SDK cannot be legally cross-compiled from Linux.",
            legal_basis="Use cross-platform UI stacks with licences compatible with Linux build hosts; WinUI requires Windows host.",
            description="Stay on Avalonia templates — already the default for CrossForge Windows Builder.",
            recipe_ids=(),
            user_actions=("Do not request WinUI templates for Linux-only builds.",),
        ),
        ComplianceStrategy(
            strategy_id="external_ai_only",
            title="External AI assistant mode",
            trigger="AI provider ToS, export rules, or Snap policy restricts bundled API keys.",
            legal_basis="User connects their own assistant; studio exposes local OpenAPI only.",
            description="Set WPS_AI_PROVIDER=external and use AI Connect prompt.",
            recipe_ids=(),
            user_actions=("Settings → AI → External assistant only.",),
            env_hints=("WPS_AI_PROVIDER=external",),
        ),
        ComplianceStrategy(
            strategy_id="nuget_prefetch_official",
            title="Prefetch NuGet from official feeds",
            trigger="Air-gapped or flaky network after SDK present.",
            legal_basis="Packages downloaded from nuget.org/microsoft feeds to local cache; no republishing.",
            description="Warm NuGet cache for faster offline builds.",
            recipe_ids=("prefetch_nuget",),
            user_actions=(),
        ),
    ]


_POLICIES = [
    {
        "id": "no_sdk_bundle",
        "rule": "Do not ship Microsoft .NET runtime/SDK inside CrossForge installer packages.",
        "allowed": ["user_machine_install", "official_feed_download", "user_provided_dotnet_root"],
        "forbidden": ["mirror_microsoft_binaries_in_installer"],
    },
    {
        "id": "ui_stack",
        "rule": "WinUI/Windows App SDK builds require a Windows host.",
        "allowed": ["avalonia", "fluent_avalonia", "winui_on_windows_host_only"],
        "forbidden": ["claim_winui_cross_compile_from_linux"],
    },
    {
        "id": "ai_connect",
        "rule": "AI features must use user-configured providers or external assistant HTTP API.",
        "allowed": ["external_assistant", "user_api_keys", "local_openapi"],
        "forbidden": ["embed_unlicensed_third_party_models_in_installer"],
    },
]


def _active_checks() -> list[dict]:
    checks: list[dict] = []
    dotnet = _dotnet()
    checks.append(
        {
            "id": "dotnet_source",
            "status": "compliant" if dotnet else "review",
            "message": "Using studio-managed or user DOTNET_ROOT" if dotnet else ".NET not configured",
            "strategy_id": "dotnet_official_fetch" if not dotnet else None,
        }
    )
    if os.environ.get("WPS_AI_PROVIDER", "").lower() == "external":
        checks.append(
            {
                "id": "ai_mode",
                "status": "compliant",
                "message": "External AI mode — maximum provider flexibility",
                "strategy_id": None,
            }
        )
    bundled = (ROOT / "toolchain" / "dotnet").is_dir() and any((ROOT / "toolchain" / "dotnet").iterdir())
    if bundled and os.environ.get("CROSSFORGE_COMMERCIAL_INSTALLER", "") == "1":
        checks.append(
            {
                "id": "installer_sdk_check",
                "status": "review",
                "message": "Verify commercial installer lite bundle excludes dotnet binaries",
                "strategy_id": "dotnet_system_sdk",
            }
        )
    return checks


def catalog() -> dict:
    active = {
        "dotnet": "studio_managed" if _dotnet() else "missing",
        "ai_provider": os.environ.get("WPS_AI_PROVIDER", "openai"),
        "ui_stack": "avalonia",
    }
    return build_catalog(policies=_POLICIES, strategies=_strategy_list(), active_mode=active)


def status() -> dict:
    return compliance_status(
        policies=_POLICIES,
        strategies=_strategies(),
        active_checks=_active_checks(),
    )


def adapt(strategy_id: str) -> dict:
    def run_recipes(ids: list[str]) -> dict:
        reg = registry()
        log: list[str] = []
        ok = True
        for rid in ids:
            result = run_recipe(reg, rid)
            log.append(str(result.get("output") or ""))
            if result.get("status") != "ok":
                ok = False
        return {"ok": ok, "output": "\n".join(log)}

    return adapt_strategy(strategy_id, strategies=_strategies(), run_recipes=run_recipes)


def auto_adapt() -> dict:
    st = status()
    log: list[str] = []
    for sid in st.get("recommended_strategies") or []:
        log.append(f"Applying {sid}…")
        log.append(str(adapt(sid).get("output") or ""))
    if not log:
        repair = repair_toolchain(include_warnings=False)
        log.append(str(repair.get("output") or ""))
    return {"ok": True, "output": "\n".join(log), "compliance": status()}
