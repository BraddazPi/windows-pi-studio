"""Legal document URLs and local paths for CrossForge Builder apps."""

from __future__ import annotations

import os
from pathlib import Path

from studio.config import ROOT
from studio.product import TRADEMARK_DISCLAIMER

LEGAL_SITE = os.environ.get("CROSSFORGE_LEGAL_SITE", "https://BraddazPi.github.io/crossforge-legal/legal").rstrip("/")
SUPPORT_EMAIL = os.environ.get("CROSSFORGE_SUPPORT_EMAIL", "braddazpi@gmail.com")
PRIVACY_EMAIL = os.environ.get("CROSSFORGE_PRIVACY_EMAIL", "braddazpi@gmail.com")
BILLING_PORTAL_URL = os.environ.get(
    "CROSSFORGE_BILLING_PORTAL",
    "https://BraddazPi.github.io/crossforge-legal/billing/index.html",
).rstrip("/")

PRIVACY_URL = f"{LEGAL_SITE}/privacy"
TERMS_URL = f"{LEGAL_SITE}/terms"
TRADEMARKS_URL = f"{LEGAL_SITE}/trademarks"
APPLE_SDK_URL = f"{LEGAL_SITE}/apple-sdk"
EXPORT_URL = f"{LEGAL_SITE}/export"
SUPPORT_URL = os.environ.get("CROSSFORGE_SUPPORT_URL", "https://BraddazPi.github.io/crossforge-legal/support.html")


def legal_dir() -> Path:
    return ROOT / "legal"


def license_path() -> Path:
    return ROOT / "LICENSE"


def notices_path() -> Path:
    return ROOT / "NOTICES.txt"


def legal_manifest() -> dict:
    """Summary for API and UI."""
    local = legal_dir()
    docs = {}
    if local.is_dir():
        for name in (
            "PRIVACY.md",
            "TERMS.md",
            "TRADEMARKS.md",
            "APPLE_SDK_LINUX.md",
            "EXPORT_COMPLIANCE.md",
        ):
            path = local / name
            if path.is_file():
                docs[name] = str(path)
    return {
        "privacy_url": PRIVACY_URL,
        "terms_url": TERMS_URL,
        "trademarks_url": TRADEMARKS_URL,
        "apple_sdk_url": APPLE_SDK_URL,
        "export_url": EXPORT_URL,
        "support_url": SUPPORT_URL,
        "support_email": SUPPORT_EMAIL,
        "privacy_email": PRIVACY_EMAIL,
        "billing_portal_url": BILLING_PORTAL_URL,
        "trademark_disclaimer": TRADEMARK_DISCLAIMER,
        "license_path": str(license_path()) if license_path().is_file() else None,
        "notices_path": str(notices_path()) if notices_path().is_file() else None,
        "local_docs": docs,
    }
