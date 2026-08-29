"""Subscription API helpers shared by studio routers."""

from __future__ import annotations

from fastapi import HTTPException

from studio.licensing import (
    ActivateRequest,
    CheckoutRequest,
    LicenseError,
    PREMIUM_FEATURES,
    SubscriptionStatusResponse,
    activate_license,
    create_checkout,
    require_premium,
    resolve_entitlement,
)
from studio.licensing.store import TRIAL_DAYS


async def subscription_payload() -> SubscriptionStatusResponse:
    ent = await resolve_entitlement()
    return SubscriptionStatusResponse(
        entitlement=ent,
        trial_days=TRIAL_DAYS,
        premium_features=PREMIUM_FEATURES,
    )


async def require_subscription() -> None:
    ent = await resolve_entitlement()
    try:
        require_premium(ent)
    except LicenseError as exc:
        raise HTTPException(402, str(exc)) from exc


__all__ = [
    "ActivateRequest",
    "CheckoutRequest",
    "subscription_payload",
    "require_subscription",
    "resolve_entitlement",
    "create_checkout",
    "activate_license",
]
