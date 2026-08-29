"""Commercial product identity for CrossForge Windows Builder."""

from __future__ import annotations

PRODUCT_NAME = "CrossForge Windows Builder"
PRODUCT_SHORT = "CrossForge Windows"
PRODUCT_SLUG = "crossforge-windows-studio"  # subscription SKU — unchanged for billing compat
PRODUCT_CLI = "crossforge-windows"
PRODUCT_TAGLINE = "Build native Windows apps from any Linux workstation"
PRODUCT_GTK_ID = "studio.crossforge.windows"
PRODUCT_WM_CLASS = "crossforge-windows-studio"

# Legacy Pi Studio identifiers (install shims)
LEGACY_NAME = "Windows Pi Studio"
LEGACY_CLI = "windows-pi-studio"
LEGACY_SLUG = "windows-pi-studio"
LEGACY_DISPLAY_NAME = "CrossForge Windows Studio"

TRADEMARK_DISCLAIMER = (
    "CrossForge is an independent Linux IDE. Not affiliated with Microsoft Corporation. "
    "This product is not Visual Studio™."
)

DEFAULT_PROJECTS_DIR = "CrossForge/Windows"
INCLUDE_DISK_TEMPLATES = False  # set WPS_INCLUDE_DISK_TEMPLATES=1 to expose disk-windows

__all__ = [
    "PRODUCT_NAME",
    "PRODUCT_SHORT",
    "PRODUCT_SLUG",
    "PRODUCT_CLI",
    "PRODUCT_TAGLINE",
    "PRODUCT_GTK_ID",
    "PRODUCT_WM_CLASS",
    "LEGACY_NAME",
    "LEGACY_CLI",
    "LEGACY_SLUG",
    "LEGACY_DISPLAY_NAME",
    "TRADEMARK_DISCLAIMER",
    "DEFAULT_PROJECTS_DIR",
    "INCLUDE_DISK_TEMPLATES",
]
