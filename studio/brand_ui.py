"""CrossForge brand mark + header widgets for GTK shells."""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

BRAND_DIR = Path(__file__).resolve().parent / "brand"
MARK_SVG = BRAND_DIR / "crossforge-mark.svg"
LOGO_SVG = BRAND_DIR / "crossforge-logo.svg"
WATERMARK_SVG = BRAND_DIR / "crossforge-watermark.svg"


def mark_path() -> Path:
    return MARK_SVG


def build_brand_header(*, product_name: str, tagline: str, mark_size: int = 32) -> Gtk.Widget:
    """Sidebar brand row: forge mark + product name + tagline."""
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    row.get_style_context().add_class("brand-header")

    if MARK_SVG.is_file():
        img = Gtk.Image.new_from_file(str(MARK_SVG))
        img.set_pixel_size(mark_size)
        row.pack_start(img, False, False, 0)
    else:
        fallback = Gtk.Label(label="CF")
        fallback.get_style_context().add_class("brand-fallback")
        row.pack_start(fallback, False, False, 0)

    text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    name_lbl = Gtk.Label(xalign=0)
    safe = GLib.markup_escape_text(product_name)
    name_lbl.set_markup(f'<span weight="600" size="large">{safe}</span>')
    sub_lbl = Gtk.Label(label=tagline, xalign=0)
    sub_lbl.get_style_context().add_class("label-muted")
    text_col.pack_start(name_lbl, False, False, 0)
    text_col.pack_start(sub_lbl, False, False, 0)
    row.pack_start(text_col, True, True, 0)
    return row


def apply_window_icon(window: Gtk.Window) -> None:
    """Set window icon from brand PNG if available, else SVG mark."""
    png = BRAND_DIR / "png" / "crossforge-64.png"
    if png.is_file():
        window.set_icon_from_file(str(png))
        return
    if MARK_SVG.is_file():
        window.set_icon_from_file(str(MARK_SVG))
