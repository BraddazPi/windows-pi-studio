"""CrossForge subscription and entitlement models."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class SubscriptionTier(str, Enum):
    trial = "trial"
    free = "free"
    pro = "pro"
    expired = "expired"


class Entitlement(BaseModel):
    active: bool = False
    tier: SubscriptionTier = SubscriptionTier.free
    product: str = ""
    plan: str = ""
    email: str | None = None
    expires_at: str | None = None
    trial_ends_at: str | None = None
    offline_grace_until: str | None = None
    manage_url: str | None = None
    checkout_url: str | None = None
    message: str = ""

    def allows_premium(self) -> bool:
        return self.active and self.tier in {SubscriptionTier.trial, SubscriptionTier.pro}


class ActivateRequest(BaseModel):
    license_token: str = Field(min_length=8, max_length=8192)


class CheckoutRequest(BaseModel):
    email: str | None = None
    success_url: str | None = None
    cancel_url: str | None = None
    product: str | None = None  # override SKU (e.g. crossforge-bundle)


class SubscriptionStatusResponse(BaseModel):
    entitlement: Entitlement
    trial_days: int
    premium_features: list[str] = Field(default_factory=list)


class LicenseError(Exception):
    """Raised when premium access is required but not granted."""

    def __init__(self, message: str, entitlement: Entitlement | None = None) -> None:
        super().__init__(message)
        self.entitlement = entitlement
