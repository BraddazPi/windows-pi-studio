"""Subscription plans and feature matrix (Adobe-style tier comparison)."""

from __future__ import annotations

import os

from studio.product import PRODUCT_NAME, PRODUCT_SLUG

BUNDLE_SLUG = "crossforge-bundle"

# Display prices — actual billing amounts live in Stripe Dashboard.
SINGLE_PRICE = os.environ.get("CROSSFORGE_PRICE_SINGLE", "£19.99")
BUNDLE_PRICE = os.environ.get("CROSSFORGE_PRICE_BUNDLE", "£39.99")
CURRENCY_LABEL = os.environ.get("CROSSFORGE_PRICE_CURRENCY", "GBP")
BILLING_INTERVAL = os.environ.get("CROSSFORGE_PRICE_INTERVAL", "month")

FEATURE_MATRIX: list[tuple[str, str, bool, bool]] = [
    # (feature_id, label, free, pro/bundle/trial)
    ("browse_projects", "Open & browse projects", True, True),
    ("unlimited_projects", "Create new projects", False, True),
    ("visual_designer", "Visual designer", False, True),
    ("cross_compile_build", "Cross-compile builds", False, True),
    ("publish_release", "Publish & release packages", False, True),
    ("ai_assistant_connect", "AI assistant (in-app chat)", False, True),
]

PLANS: list[dict[str, str | list[str]]] = [
    {
        "id": "free",
        "name": "Free",
        "price": "£0",
        "tagline": "Explore the IDE and existing projects",
        "cta": "Current plan",
        "features": [row[1] for row in FEATURE_MATRIX if row[2]],
    },
    {
        "id": "pro",
        "name": f"{PRODUCT_NAME} Pro",
        "price": f"{SINGLE_PRICE}/{BILLING_INTERVAL}",
        "tagline": "Full build, publish, designer, and AI for this studio",
        "cta": "Subscribe",
        "product_slug": PRODUCT_SLUG,
        "features": [row[1] for row in FEATURE_MATRIX if row[3]],
    },
    {
        "id": "bundle",
        "name": "CrossForge All Builders",
        "price": f"{BUNDLE_PRICE}/{BILLING_INTERVAL}",
        "tagline": "Windows + Android + macOS — one subscription",
        "cta": "Subscribe to bundle",
        "product_slug": BUNDLE_SLUG,
        "features": [
            "All three CrossForge Builder apps",
            "Windows (Avalonia / Fluent)",
            "Android (Compose / API 35)",
            "macOS (Swift / Apple SDK)",
            "Shared license token across studios",
        ],
    },
]

FEATURE_LABELS: dict[str, str] = {row[0]: row[1] for row in FEATURE_MATRIX}


def feature_label(feature_id: str) -> str:
    return FEATURE_LABELS.get(feature_id, feature_id.replace("_", " ").title())


def upgrade_message(feature_id: str, *, product_name: str = PRODUCT_NAME) -> str:
    label = feature_label(feature_id)
    return (
        f"{label} requires a CrossForge Pro subscription or active trial.\n\n"
        f"Subscribe to {product_name} Pro, or CrossForge All Builders to unlock "
        "Windows, Android, and macOS studios."
    )
