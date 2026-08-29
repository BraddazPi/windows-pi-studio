"""Local subscription cache and trial bootstrap."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from studio.licensing.models import Entitlement, SubscriptionTier

TRIAL_DAYS = int(os.environ.get("CROSSFORGE_TRIAL_DAYS", "14"))
OFFLINE_GRACE_HOURS = int(os.environ.get("CROSSFORGE_OFFLINE_GRACE_HOURS", "72"))


def _config_root(product_slug: str) -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    snap = os.environ.get("SNAP_USER_DATA")
    if snap:
        return Path(snap) / "config" / product_slug
    return Path(base) / "crossforge" / product_slug


def _state_path(product_slug: str) -> Path:
    return _config_root(product_slug) / "subscription.json"


def machine_fingerprint() -> str:
    parts = [
        platform.node(),
        platform.machine(),
        str(uuid.getnode()),
        os.environ.get("SNAP_INSTANCE_NAME", ""),
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:32]


def load_state(product_slug: str) -> dict:
    path = _state_path(product_slug)
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def save_state(product_slug: str, state: dict) -> None:
    path = _state_path(product_slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def ensure_trial_started(product_slug: str) -> dict:
    state = load_state(product_slug)
    fp = machine_fingerprint()
    if state.get("machine_fp") != fp:
        state = {"machine_fp": fp}
    if not state.get("trial_started"):
        state["trial_started"] = datetime.now(timezone.utc).isoformat()
        save_state(product_slug, state)
    return state


def trial_entitlement(product_slug: str, product_name: str) -> Entitlement | None:
    state = ensure_trial_started(product_slug)
    started = _parse_iso(state.get("trial_started"))
    if not started:
        return None
    ends = started + timedelta(days=TRIAL_DAYS)
    now = datetime.now(timezone.utc)
    if now <= ends:
        return Entitlement(
            active=True,
            tier=SubscriptionTier.trial,
            product=product_slug,
            plan="trial",
            trial_ends_at=ends.isoformat(),
            message=f"{product_name} trial — {max(0, (ends - now).days)} day(s) left",
        )
    return Entitlement(
        active=False,
        tier=SubscriptionTier.expired,
        product=product_slug,
        plan="trial_expired",
        trial_ends_at=ends.isoformat(),
        message="Trial ended — subscribe to continue using build, publish, and AI features.",
    )


def cache_entitlement(product_slug: str, entitlement: Entitlement, license_token: str | None = None) -> None:
    state = ensure_trial_started(product_slug)
    state["cached_entitlement"] = entitlement.model_dump()
    state["cached_at"] = datetime.now(timezone.utc).isoformat()
    if license_token:
        state["license_token"] = license_token
    save_state(product_slug, state)


def cached_entitlement(product_slug: str) -> Entitlement | None:
    state = load_state(product_slug)
    raw = state.get("cached_entitlement")
    if not isinstance(raw, dict):
        return None
    ent = Entitlement.model_validate(raw)
    cached_at = _parse_iso(state.get("cached_at"))
    if not cached_at:
        return None
    grace = cached_at + timedelta(hours=OFFLINE_GRACE_HOURS)
    ent.offline_grace_until = grace.isoformat()
    if datetime.now(timezone.utc) <= grace:
        return ent
    return None


def stored_license_token(product_slug: str) -> str | None:
    tok = load_state(product_slug).get("license_token")
    return str(tok) if tok else None
