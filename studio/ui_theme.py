"""CrossForge unified UI theme — Cursor / VS Code dark aesthetic."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk

# Design tokens (reference — GTK CSS uses literal hex)
CF_BG = "#1e1e1e"
CF_BG_ELEVATED = "#252526"
CF_BG_OVERLAY = "#2d2d2d"
CF_BG_INSET = "#181818"
CF_TEXT = "#cccccc"
CF_TEXT_MUTED = "#858585"
CF_BORDER = "#3c3c3c"
CF_ACCENT = "#007acc"
CF_ACCENT_HOVER = "#1a8ad4"
CF_BRAND = "#4ec9b0"
CF_WARNING = "#dcdcaa"
CF_SUCCESS = "#4ec9b0"
CF_SELECTION = "#264f78"
CF_FONT = "Inter, Segoe UI, Piboto, DejaVu Sans, sans-serif"

_GTK_BASE = f"""
window, box, list, listbox, entry, textview, frame, scrolledwindow, stack {{
  background-color: {CF_BG};
  color: {CF_TEXT};
  font-family: {CF_FONT};
  font-size: 13px;
}}
headerbar {{
  background-color: {CF_BG_OVERLAY};
  color: {CF_TEXT};
  border-bottom: 1px solid {CF_BORDER};
  padding: 4px 8px;
}}
headerbar button {{
  background-color: transparent;
  border: 1px solid transparent;
  border-radius: 6px;
  padding: 4px 10px;
  color: {CF_TEXT_MUTED};
}}
headerbar button:hover {{
  background-color: {CF_BG_ELEVATED};
  color: {CF_TEXT};
  border-color: {CF_BORDER};
}}
button {{
  background-image: none;
  background-color: {CF_BG_ELEVATED};
  color: {CF_TEXT};
  border: 1px solid {CF_BORDER};
  border-radius: 6px;
  padding: 7px 14px;
}}
button.suggested-action, button.primary {{
  background-color: {CF_ACCENT};
  color: #ffffff;
  border-color: {CF_ACCENT};
  font-weight: 600;
}}
button:hover {{ background-color: {CF_BG_OVERLAY}; }}
button.primary:hover, button.suggested-action:hover {{
  background-color: {CF_ACCENT_HOVER};
  border-color: {CF_ACCENT_HOVER};
}}
button:focus, entry:focus, textview:focus {{
  outline: none;
  border-color: {CF_ACCENT};
}}
entry, textview, textview text {{
  background-color: {CF_BG_INSET};
  color: {CF_TEXT};
  border: 1px solid {CF_BORDER};
  border-radius: 6px;
  padding: 6px 8px;
}}
.label-muted {{ color: {CF_TEXT_MUTED}; font-size: 12px; }}
.label-brand {{
  color: {CF_TEXT};
  font-weight: 600;
  font-size: 20px;
  letter-spacing: -0.02em;
}}
.label-status {{ color: {CF_WARNING}; font-weight: 600; font-size: 12px; }}
.brand-header {{ padding-bottom: 8px; margin-bottom: 4px; }}
.brand-fallback {{
  font-weight: 700;
  color: {CF_ACCENT};
  min-width: 32px;
  min-height: 32px;
}}
separator {{ background-color: {CF_BORDER}; }}
progressbar trough {{
  background-color: {CF_BG_INSET};
  border-radius: 4px;
}}
progressbar progress {{
  background-color: {CF_ACCENT};
  border-radius: 4px;
}}
list row:hover, listbox row:hover {{
  background-color: {CF_BG_ELEVATED};
}}
list row:selected, listbox row:selected {{
  background-color: {CF_SELECTION};
  color: #ffffff;
}}
"""

_GTK_MENUS = f"""
combobox {{
  background-color: {CF_BG_INSET};
  color: {CF_TEXT};
}}
combobox button {{
  background-color: {CF_BG_INSET};
  color: {CF_TEXT};
  border: 1px solid {CF_BORDER};
  border-radius: 6px;
  padding: 4px 8px;
}}
combobox button cellview {{
  background-color: transparent;
  color: {CF_TEXT};
}}
combobox arrow {{ color: {CF_TEXT_MUTED}; }}
.menu, menu, popover, popover.background, popover contents, popover .box {{
  background-color: {CF_BG_OVERLAY};
  color: {CF_TEXT};
  border: 1px solid {CF_BORDER};
}}
menuitem, .menuitem {{
  background-color: {CF_BG_OVERLAY};
  color: {CF_TEXT};
  padding: 8px 14px;
}}
menuitem:hover, menuitem:selected, .menuitem:hover, .menuitem:selected {{
  background-color: {CF_SELECTION};
  color: #ffffff;
}}
popover treeview, popover treeview.view {{
  background-color: {CF_BG_OVERLAY};
  color: {CF_TEXT};
}}
popover treeview:selected, popover treeview selection {{
  background-color: {CF_SELECTION};
  color: #ffffff;
}}
"""

_GTK_STUDIO = f"""
.sidebar {{
  background-color: {CF_BG_ELEVATED};
  border-right: 1px solid {CF_BORDER};
  min-width: 200px;
  padding: 8px 6px;
}}
.nav-btn {{
  background-color: transparent;
  border: 1px solid transparent;
  border-radius: 6px;
  color: {CF_TEXT_MUTED};
  padding: 8px 12px;
  text-align: left;
  margin: 2px 4px;
}}
.nav-btn:hover {{
  background-color: {CF_BG_OVERLAY};
  color: {CF_TEXT};
}}
.nav-btn.active {{
  background-color: {CF_SELECTION};
  border-color: {CF_ACCENT};
  color: #ffffff;
}}
.chat-pane {{
  background-color: {CF_BG_ELEVATED};
  border-left: 1px solid {CF_BORDER};
  min-width: 320px;
}}
.card {{
  background-color: {CF_BG_OVERLAY};
  border: 1px solid {CF_BORDER};
  border-radius: 8px;
  padding: 16px;
}}
.project-row {{
  padding: 10px 12px;
  border-bottom: 1px solid {CF_BORDER};
}}
.setup-steps {{
  background-color: {CF_BG_INSET};
  border: 1px solid {CF_BORDER};
  border-radius: 8px;
  padding: 4px;
}}
.setup-steps row {{
  padding: 8px 10px;
  border-bottom: 1px solid {CF_BORDER};
}}
.setup-steps row:last-child {{ border-bottom: none; }}
"""

_GTK_PHONE = f"""
.phone {{
  background-color: {CF_BG_INSET};
  border: 2px solid {CF_BORDER};
  border-radius: 28px;
  padding: 14px;
}}
.phone-inner {{
  background-color: {CF_BG};
  border-radius: 18px;
  min-width: 280px;
  min-height: 520px;
}}
"""

_GTK_MAC = f"""
.mac-window {{
  background-color: {CF_BG_INSET};
  border: 2px solid {CF_BORDER};
  border-radius: 12px;
  padding: 0;
}}
.mac-inner {{
  background-color: {CF_BG};
  border-radius: 8px;
  min-width: 320px;
  min-height: 480px;
  padding: 8px;
}}
"""

_GTK_SNAP_DESK = f"""
.sidebar {{
  background-color: {CF_BG_ELEVATED};
  border-right: 1px solid {CF_BORDER};
  min-width: 320px;
}}
.inbox-row {{
  padding: 10px 12px;
  border-bottom: 1px solid {CF_BORDER};
}}
.inbox-row.attention {{
  border-left: 3px solid {CF_ACCENT};
  background-color: {CF_BG_ELEVATED};
}}
.badge-store {{ color: {CF_SUCCESS}; font-size: 11px; font-weight: 600; }}
.badge-forum {{ color: {CF_WARNING}; font-size: 11px; font-weight: 600; }}
.message-card {{
  background-color: {CF_BG_OVERLAY};
  border: 1px solid {CF_BORDER};
  border-radius: 8px;
  padding: 12px;
  margin: 6px 0;
}}
"""


def gtk_css_studio(*, device: str | None = None) -> str:
    parts = [_GTK_BASE, _GTK_MENUS, _GTK_STUDIO]
    if device == "phone":
        parts.append(_GTK_PHONE)
    elif device == "mac":
        parts.append(_GTK_MAC)
    return "\n".join(parts)


def gtk_css_snap_desk() -> str:
    return "\n".join([_GTK_BASE, _GTK_MENUS, _GTK_SNAP_DESK])


def apply_gtk_theme(css: str) -> None:
    """Load CrossForge GTK CSS and prefer dark theme."""
    settings = Gtk.Settings.get_default()
    if settings:
        settings.set_property("gtk-application-prefer-dark-theme", True)
    provider = Gtk.CssProvider()
    provider.load_from_data(css.encode("utf-8"))
    screen = Gdk.Screen.get_default()
    if screen:
        Gtk.StyleContext.add_provider_for_screen(
            screen,
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )


# Designer widget selection highlight (Cursor accent blue @ 25%)
SELECTION_RGBA = Gdk.RGBA(0.0, 0.478, 0.8, 0.25)
