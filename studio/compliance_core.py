"""Shared compliance engine — legal adaptation, not license evasion."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from studio.config import SETTINGS
from studio.product import PRODUCT_SLUG

# Hard reject proposals that suggest illegal or non-compliant patterns.
_FORBIDDEN_PROPOSAL_PATTERNS = re.compile(
    r"(?i)(pirate|crack|keygen|circumvent.{0,20}drm|"
    r"redistribut.{0,30}(apple|google|microsoft).{0,20}sdk.{0,20}(installer|bundle|ship)|"
    r"ignore.{0,15}eula|violate.{0,15}licen)",
)


@dataclass(frozen=True)
class ComplianceStrategy:
    strategy_id: str
    title: str
    trigger: str
    legal_basis: str
    description: str
    recipe_ids: tuple[str, ...]
    user_actions: tuple[str, ...]
    env_hints: tuple[str, ...] = ()
    risk: str = "low"  # low | medium — never "high" without human review


def config_compliance_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "crossforge" / PRODUCT_SLUG / "compliance"


def workspace_compliance_dir() -> Path:
    return SETTINGS.projects_dir / ".crossforge" / "compliance"


def proposals_dir() -> Path:
    d = workspace_compliance_dir() / "proposals"
    d.mkdir(parents=True, exist_ok=True)
    return d


def approved_strategies_dir() -> Path:
    d = workspace_compliance_dir() / "approved"
    d.mkdir(parents=True, exist_ok=True)
    return d


def validate_proposal_text(text: str) -> str | None:
    if _FORBIDDEN_PROPOSAL_PATTERNS.search(text):
        return (
            "Proposal rejected: must not suggest piracy, DRM circumvention, "
            "or redistributing third-party SDKs inside CrossForge installers."
        )
    if len(text.strip()) < 40:
        return "Proposal too short — include legal_basis, trigger, and compliant steps."
    return None


def save_proposal(
    *,
    title: str,
    trigger: str,
    legal_basis: str,
    description: str,
    steps: list[str],
    recipe_script: str | None = None,
    author: str = "ai",
) -> dict:
    blob = f"{title}\n{trigger}\n{legal_basis}\n{description}\n" + "\n".join(steps)
    if recipe_script:
        blob += "\n" + recipe_script
    err = validate_proposal_text(blob)
    if err:
        return {"status": "error", "output": err}

    slug = re.sub(r"[^a-z0-9_-]+", "-", title.lower()).strip("-")[:48] or "proposal"
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    pid = f"{ts}-{slug}"
    payload = {
        "id": pid,
        "title": title,
        "trigger": trigger,
        "legal_basis": legal_basis,
        "description": description,
        "steps": steps,
        "author": author,
        "status": "pending_review",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    path = proposals_dir() / f"{pid}.json"
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if recipe_script:
        script_path = proposals_dir() / f"{pid}.sh"
        script_path.write_text(recipe_script.strip() + "\n", encoding="utf-8")
        script_path.chmod(script_path.stat().st_mode | 0o755)
        payload["script_path"] = str(script_path)
    return {
        "status": "ok",
        "proposal_id": pid,
        "path": str(path),
        "output": (
            f"Saved compliance proposal {pid} for human review. "
            "Approved strategies can be activated via POST /api/compliance/approve."
        ),
    }


def list_proposals() -> list[dict]:
    out: list[dict] = []
    for path in sorted(proposals_dir().glob("*.json"), reverse=True):
        try:
            out.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return out


def approve_proposal(proposal_id: str) -> dict:
    src = proposals_dir() / f"{proposal_id}.json"
    if not src.is_file():
        return {"status": "error", "output": f"Unknown proposal: {proposal_id}"}
    dest = approved_strategies_dir() / f"{proposal_id}.json"
    data = json.loads(src.read_text(encoding="utf-8"))
    data["status"] = "approved"
    data["approved_at"] = datetime.now(timezone.utc).isoformat()
    dest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    script_src = proposals_dir() / f"{proposal_id}.sh"
    if script_src.is_file():
        script_dest = SETTINGS.projects_dir / ".crossforge" / "toolchain" / "recipes" / f"compliance_{proposal_id}.sh"
        script_dest.parent.mkdir(parents=True, exist_ok=True)
        script_dest.write_text(script_src.read_text(encoding="utf-8"), encoding="utf-8")
        script_dest.chmod(script_dest.stat().st_mode | 0o755)
        meta = {
            "title": data.get("title", proposal_id),
            "description": data.get("description", "Approved compliance adaptation"),
            "category": "compliance",
        }
        script_dest.with_suffix(".json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return {"status": "ok", "output": f"Approved {proposal_id} — recipe available as custom_compliance_{proposal_id}"}


def build_catalog(
    *,
    policies: list[dict[str, Any]],
    strategies: list[ComplianceStrategy],
    active_mode: dict[str, str],
) -> dict:
    return {
        "product": PRODUCT_SLUG,
        "policies": policies,
        "strategies": [
            {
                "id": s.strategy_id,
                "title": s.title,
                "trigger": s.trigger,
                "legal_basis": s.legal_basis,
                "description": s.description,
                "recipe_ids": list(s.recipe_ids),
                "user_actions": list(s.user_actions),
                "env_hints": list(s.env_hints),
                "risk": s.risk,
            }
            for s in strategies
        ],
        "active_mode": active_mode,
        "principles": [
            "Never redistribute Apple, Google, or Microsoft SDKs inside CrossForge installers.",
            "Always prefer user acceptance + official vendor download endpoints.",
            "Subscriptions cover IDE/orchestration — not third-party SDK licences.",
            "AI proposals require legal_basis and human approval before activation.",
            "When law or licence terms change, switch strategy — do not circumvent protection.",
        ],
        "proposal_dirs": {
            "pending": str(proposals_dir()),
            "approved": str(approved_strategies_dir()),
        },
    }


def adapt_strategy(
    strategy_id: str,
    *,
    strategies: dict[str, ComplianceStrategy],
    run_recipes: Callable[[list[str]], dict],
) -> dict:
    strategy = strategies.get(strategy_id)
    if strategy is None:
        return {"status": "error", "output": f"Unknown strategy: {strategy_id}"}
    log = [
        f"Strategy: {strategy.title}",
        f"Legal basis: {strategy.legal_basis}",
        f"Trigger: {strategy.trigger}",
    ]
    if strategy.env_hints:
        log.append("Environment hints:")
        log.extend(f"  {h}" for h in strategy.env_hints)
    if strategy.user_actions:
        log.append("User actions required:")
        log.extend(f"  - {a}" for a in strategy.user_actions)
    if strategy.recipe_ids:
        result = run_recipes(list(strategy.recipe_ids))
        log.append(str(result.get("output") or ""))
        return {
            "status": "ok" if result.get("ok", True) else "warn",
            "strategy_id": strategy_id,
            "output": "\n".join(log),
        }
    return {"status": "ok", "strategy_id": strategy_id, "output": "\n".join(log)}


def compliance_status(
    *,
    policies: list[dict[str, Any]],
    strategies: dict[str, ComplianceStrategy],
    active_checks: list[dict[str, Any]],
) -> dict:
    violations = [c for c in active_checks if c.get("status") == "non_compliant"]
    warnings = [c for c in active_checks if c.get("status") == "review"]
    recommended = []
    for c in violations + warnings:
        sid = c.get("strategy_id")
        if sid and sid in strategies:
            recommended.append(sid)
    return {
        "compliant": not violations,
        "needs_review": bool(warnings),
        "checks": active_checks,
        "recommended_strategies": recommended,
        "pending_proposals": len(list(proposals_dir().glob("*.json"))),
        "policy_count": len(policies),
    }
