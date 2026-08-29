"""Toolchain health, repair, and extensible recipes for CrossForge Windows Builder."""

from __future__ import annotations

import subprocess
from pathlib import Path

from studio.build_service import _dotnet
from studio.config import ROOT, SETTINGS
from studio.product import PRODUCT_NAME
from studio.setup_wizard_ui import WizardStep, offer_setup_wizard
from studio.toolchain_recipes import (
    Recipe,
    ensure_recipe_dirs,
    list_recipe_manifest,
    merge_registry,
    run_recipe,
    save_experiment_recipe,
    _run_script,
    _script_recipe,
)


def _install_dotnet() -> dict:
    script = ROOT / "scripts" / "install-dotnet.sh"
    if not script.is_file():
        return {"status": "error", "output": f"Missing {script}"}
    proc = subprocess.run(
        ["bash", str(script)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60 * 30,
    )
    out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[-12000:]
    ok = proc.returncode == 0 and _dotnet() is not None
    return {"status": "ok" if ok else "error", "output": out}


def _prefetch_nuget() -> dict:
    script = ROOT / "scripts" / "prefetch-nuget.sh"
    if not script.is_file():
        return {"status": "error", "output": f"Missing {script}"}
    return _run_script(script, timeout_sec=60 * 60)


def _builtin_registry() -> dict[str, Recipe]:
    reg: dict[str, Recipe] = {
        "dotnet_install": Recipe(
            recipe_id="dotnet_install",
            title="Install .NET SDK",
            description="Official Microsoft .NET SDK into toolchain/dotnet",
            run=_install_dotnet,
            category="repair",
        ),
        "prefetch_nuget": _script_recipe(
            "prefetch_nuget",
            "Prefetch NuGet packages",
            "Warm the studio NuGet cache for offline Windows builds",
            ROOT / "scripts" / "prefetch-nuget.sh",
        ),
    }
    return reg


def registry() -> dict[str, Recipe]:
    ensure_recipe_dirs()
    return merge_registry(_builtin_registry())


def wizard_steps() -> list[WizardStep]:
    reg = registry()
    dotnet = reg["dotnet_install"]
    return [
        WizardStep(
            step_id="dotnet",
            title=dotnet.title,
            blurb=dotnet.description,
            is_done=lambda: _dotnet() is not None,
            run=dotnet.run,
        ),
    ]


def _check_nuget_cache() -> dict:
    cache = SETTINGS.toolchain_dir / "nuget-cache"
    if not cache.is_dir():
        return {
            "id": "nuget_cache",
            "status": "warn",
            "message": "NuGet cache empty — first build may download many packages.",
            "recipe_id": "prefetch_nuget",
        }
    if not any(cache.iterdir()):
        return {
            "id": "nuget_cache",
            "status": "warn",
            "message": "NuGet cache empty — run prefetch for faster builds.",
            "recipe_id": "prefetch_nuget",
        }
    return {
        "id": "nuget_cache",
        "status": "ok",
        "message": f"NuGet cache ready at {cache}",
        "recipe_id": "prefetch_nuget",
    }


def health_report() -> dict:
    ensure_recipe_dirs()
    checks: list[dict] = []
    dotnet = _dotnet()
    checks.append(
        {
            "id": "dotnet",
            "status": "ok" if dotnet else "error",
            "message": f".NET SDK ready: {dotnet}" if dotnet else ".NET SDK missing — builds will fail.",
            "recipe_id": "dotnet_install",
        }
    )
    checks.append(_check_nuget_cache())
    script = ROOT / "scripts" / "install-dotnet.sh"
    checks.append(
        {
            "id": "install_script",
            "status": "ok" if script.is_file() else "error",
            "message": "Install script present" if script.is_file() else f"Missing {script}",
            "recipe_id": None,
        }
    )
    errors = sum(1 for c in checks if c["status"] == "error")
    warns = sum(1 for c in checks if c["status"] == "warn")
    healthy = errors == 0
    score = "healthy" if healthy and warns == 0 else ("degraded" if healthy else "broken")
    payload = {
        "healthy": healthy,
        "score": score,
        "errors": errors,
        "warnings": warns,
        "checks": checks,
        "recipes": list_recipe_manifest(registry()),
        "recipe_dirs": [str(SETTINGS.projects_dir / ".crossforge" / "toolchain" / "recipes")],
    }
    try:
        from studio import compliance

        comp = compliance.status()
        payload["compliance"] = {
            "compliant": comp.get("compliant"),
            "needs_review": comp.get("needs_review"),
            "recommended_strategies": comp.get("recommended_strategies") or [],
            "pending_proposals": comp.get("pending_proposals", 0),
        }
    except Exception:  # noqa: BLE001
        payload["compliance"] = None
    return payload


def setup_status() -> dict:
    steps = wizard_steps()
    pending = [s.step_id for s in steps if not s.is_done()]
    return {
        "ready": not pending,
        "pending": pending,
        "steps": [{"id": s.step_id, "title": s.title, "done": s.is_done()} for s in steps],
    }


def repair_toolchain(*, recipe_ids: list[str] | None = None, include_warnings: bool = False) -> dict:
    ensure_recipe_dirs()
    reg = registry()
    log: list[str] = []
    if recipe_ids:
        for rid in recipe_ids:
            log.append(f"Recipe: {rid}")
            result = run_recipe(reg, rid)
            log.append(str(result.get("output") or ""))
            if result.get("status") != "ok":
                return {"ok": False, "output": "\n".join(log), "health": health_report()}
    else:
        for step in wizard_steps():
            if step.is_done():
                continue
            log.append(f"Running: {step.title}")
            result = step.run()
            log.append(str(result.get("output") or "")[-4000:])
            if result.get("status") != "ok" and not step.is_done():
                return {"ok": False, "output": "\n".join(log), "health": health_report()}
        if include_warnings:
            for check in health_report()["checks"]:
                if check["status"] != "warn" or not check.get("recipe_id"):
                    continue
                rid = check["recipe_id"]
                log.append(f"Maintenance: {rid}")
                log.append(str(run_recipe(reg, rid).get("output") or ""))
    report = health_report()
    try:
        from studio import compliance

        comp = compliance.status()
        if comp.get("recommended_strategies"):
            log.append("Applying recommended compliance strategies…")
            adapt = compliance.auto_adapt()
            log.append(str(adapt.get("output") or ""))
            report = health_report()
    except Exception:  # noqa: BLE001
        pass
    return {"ok": report["healthy"], "output": "\n".join(log), "health": report}


def run_all_pending() -> dict:
    return repair_toolchain()


def maybe_show_wizard(parent, *, on_complete=None) -> None:
    steps = wizard_steps()
    if all(s.is_done() for s in steps):
        report = health_report()
        if report["healthy"] and report["warnings"] == 0:
            return
        failed = [s for s in steps if not s.is_done()]
        if not failed:
            warn_steps = [
                WizardStep(
                    step_id=c["id"],
                    title=c["id"].replace("_", " ").title(),
                    blurb=c["message"],
                    is_done=lambda: True,
                    run=lambda rid=c["recipe_id"]: run_recipe(registry(), rid or ""),
                )
                for c in report["checks"]
                if c["status"] == "warn" and c.get("recipe_id")
            ]
            if warn_steps:
                offer_setup_wizard(
                    parent,
                    product_name=f"{PRODUCT_NAME} — tune-up",
                    steps=warn_steps,
                    on_complete=on_complete,
                )
            return
    offer_setup_wizard(
        parent,
        product_name=PRODUCT_NAME,
        steps=steps,
        on_complete=lambda: _maybe_health_repair(parent, on_complete=on_complete),
    )


def _maybe_health_repair(parent, *, on_complete=None) -> None:
    report = health_report()
    if report["healthy"]:
        if on_complete:
            on_complete()
        return
    repair_steps = []
    reg = registry()
    for check in report["checks"]:
        if check["status"] not in {"error", "warn"}:
            continue
        rid = check.get("recipe_id")
        if not rid or rid not in reg:
            continue
        recipe = reg[rid]
        repair_steps.append(
            WizardStep(
                step_id=check["id"],
                title=recipe.title,
                blurb=check["message"],
                is_done=lambda r=recipe: _recipe_done(r),
                run=recipe.run,
            )
        )
    if not repair_steps:
        if on_complete:
            on_complete()
        return
    offer_setup_wizard(
        parent,
        product_name=f"{PRODUCT_NAME} — repair",
        steps=repair_steps,
        on_complete=on_complete,
    )


def _recipe_done(recipe: Recipe) -> bool:
    rid = recipe.recipe_id
    if rid == "dotnet_install":
        return _dotnet() is not None
    if rid == "prefetch_nuget":
        cache = SETTINGS.toolchain_dir / "nuget-cache"
        return cache.is_dir() and any(cache.iterdir())
    return False
