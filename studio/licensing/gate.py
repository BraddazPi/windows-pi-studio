"""Premium entitlement checks — enforce before premium actions (Adobe-style proactive gating)."""

from __future__ import annotations

import asyncio

from studio.licensing.client import require_premium, resolve_entitlement
from studio.licensing.models import Entitlement, LicenseError
from studio.licensing.plans import upgrade_message
from studio.product import PRODUCT_NAME


async def current_entitlement() -> Entitlement:
    return await resolve_entitlement()


def current_entitlement_sync() -> Entitlement:
    return asyncio.run(current_entitlement())


async def ensure_premium(feature: str) -> Entitlement:
    """Return entitlement if premium access is allowed; raise LicenseError otherwise."""
    ent = await resolve_entitlement()
    try:
        require_premium(ent)
    except LicenseError as exc:
        msg = upgrade_message(feature, product_name=PRODUCT_NAME)
        raise LicenseError(msg, ent) from exc
    return ent


def ensure_premium_sync(feature: str) -> Entitlement:
    return asyncio.run(ensure_premium(feature))


def has_premium_sync() -> bool:
    return current_entitlement_sync().allows_premium()
