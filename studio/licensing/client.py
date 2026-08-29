"""Remote entitlement checks and Stripe checkout hand-off."""

from __future__ import annotations

import os
from typing import Any

import httpx

from studio.legal_info import BILLING_PORTAL_URL
from studio.licensing.models import ActivateRequest, CheckoutRequest, Entitlement, SubscriptionTier
from studio.licensing.store import (
    cache_entitlement,
    cached_entitlement,
    stored_license_token,
    trial_entitlement,
)
from studio.product import PRODUCT_NAME, PRODUCT_SLUG

PREMIUM_FEATURES = [
    "unlimited_projects",
    "visual_designer",
    "cross_compile_build",
    "publish_release",
    "ai_assistant_connect",
]

DEV_UNLOCK = os.environ.get("CROSSFORGE_DEV_UNLOCK", "").lower() in {"1", "true", "yes"}


def license_api_base() -> str:
    return os.environ.get(
        "CROSSFORGE_LICENSE_API",
        "https://license.crossforge.studio",
    ).rstrip("/")


def stripe_publishable_key() -> str | None:
    key = os.environ.get("CROSSFORGE_STRIPE_PUBLISHABLE_KEY", "").strip()
    return key or None


async def fetch_entitlement(token: str | None = None) -> Entitlement | None:
    if not token:
        token = stored_license_token(PRODUCT_SLUG)
    if not token:
        return None
    url = f"{license_api_base()}/v1/entitlement"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, params={"token": token, "product": PRODUCT_SLUG})
        if resp.status_code != 200:
            return None
        data = resp.json()
        ent = Entitlement.model_validate(data)
        if ent.active:
            cache_entitlement(PRODUCT_SLUG, ent, license_token=token)
        return ent
    except httpx.HTTPError:
        return cached_entitlement(PRODUCT_SLUG)


async def create_checkout(req: CheckoutRequest) -> dict[str, Any]:
    url = f"{license_api_base()}/v1/checkout/session"
    sku = (req.product or PRODUCT_SLUG).strip()
    payload = {
        "product": sku,
        "email": req.email,
        "success_url": req.success_url,
        "cancel_url": req.cancel_url,
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, json=payload)
    resp.raise_for_status()
    return resp.json()


async def activate_license(req: ActivateRequest) -> Entitlement:
    url = f"{license_api_base()}/v1/activate"
    payload = {"token": req.license_token, "product": PRODUCT_SLUG}
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, json=payload)
    if resp.status_code >= 400:
        raise ValueError(resp.text)
    ent = Entitlement.model_validate(resp.json())
    cache_entitlement(PRODUCT_SLUG, ent, license_token=req.license_token)
    return ent


async def resolve_entitlement() -> Entitlement:
    if DEV_UNLOCK:
        return Entitlement(
            active=True,
            tier=SubscriptionTier.pro,
            product=PRODUCT_SLUG,
            plan="dev_unlock",
            message="Developer unlock enabled (CROSSFORGE_DEV_UNLOCK).",
        )

    remote = await fetch_entitlement()
    if remote and remote.allows_premium():
        return remote

    cached = cached_entitlement(PRODUCT_SLUG)
    if cached and cached.allows_premium():
        cached.message = cached.message or "Subscription active (offline cache)."
        return cached

    trial = trial_entitlement(PRODUCT_SLUG, PRODUCT_NAME)
    if trial and trial.allows_premium():
        return trial

    if trial:
        return trial

    return Entitlement(
        active=False,
        tier=SubscriptionTier.expired,
        product=PRODUCT_SLUG,
        plan="none",
        message="Subscribe to unlock CrossForge premium features.",
        checkout_url=BILLING_PORTAL_URL,
    )


async def billing_portal_url(token: str) -> str:
    """Return Stripe Customer Portal URL for a license token."""
    tok = token.strip()
    if not tok:
        raise ValueError("License token is required.")
    url = f"{license_api_base()}/v1/portal"
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(url, params={"token": tok})
    if resp.status_code == 404:
        raise ValueError("No billing profile for this token — subscribe first.")
    resp.raise_for_status()
    data = resp.json()
    portal = str(data.get("portal_url") or "").strip()
    if not portal:
        raise ValueError("Billing portal URL not returned.")
    return portal


async def license_server_health() -> dict[str, Any]:
    url = f"{license_api_base()}/health"
    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.get(url)
    resp.raise_for_status()
    return resp.json()


def require_premium(ent: Entitlement) -> None:
    from studio.licensing.models import LicenseError

    if ent.allows_premium():
        return
    raise LicenseError(ent.message or "Subscription required.", ent)
