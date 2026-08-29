"""Native GTK desktop shell for CrossForge Windows Builder."""

from __future__ import annotations

import asyncio
import threading
from typing import Any, Callable

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from studio import ai_bridge, build_service, projects
from studio.ai_attachments import save_upload_path
from studio.ai_config import load_ai_settings
from studio.config import SETTINGS
from studio.models import ProjectCreate
from studio.product import PRODUCT_GTK_ID, PRODUCT_NAME, PRODUCT_SLUG, PRODUCT_TAGLINE
from studio.setup_wizard import maybe_show_wizard
from studio.ai_connect_dialog import maybe_show_ai_connect_dialog, show_ai_connect_dialog
from studio.legal_info import BILLING_PORTAL_URL
from studio.licensing.client import billing_portal_url
from studio.licensing.gate import current_entitlement_sync
from studio.licensing.models import LicenseError
from studio.licensing.store import stored_license_token
from studio.shell_pages import (
    build_account_page,
    build_ai_settings_page,
    build_assistant_page,
    build_legal_page,
)
from studio.upgrade_dialog import show_upgrade_dialog

from studio.brand_ui import apply_window_icon, build_brand_header
from studio.ui_theme import apply_gtk_theme, gtk_css_studio

APP_ID = PRODUCT_GTK_ID


def _idle(fn: Callable[[], None]) -> None:
    GLib.idle_add(fn)


class CrossForgeWindowsApp(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID)
        self.window: Gtk.ApplicationWindow | None = None
        self.stack: Gtk.Stack | None = None
        self.status_label: Gtk.Label | None = None
        self.project_list: Gtk.ListBox | None = None
        self.build_log: Gtk.TextView | None = None
        self.chat_buf: Gtk.TextBuffer | None = None
        self.chat_input: Gtk.Entry | None = None
        self.active_project: str | None = None
        self.name_entry = Gtk.Entry()
        self.label_entry = Gtk.Entry()
        self.template_combo = Gtk.ComboBoxText()
        self._nav_buttons: dict[str, Gtk.Button] = {}
        self.sub_badge: Gtk.Label | None = None
        self._pending_attachments: list[dict[str, str]] = []
        self._attach_label: Gtk.Label | None = None

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        SETTINGS.projects_dir.mkdir(parents=True, exist_ok=True)

    def do_activate(self) -> None:
        if self.window:
            self.window.present()
            return

        apply_gtk_theme(gtk_css_studio())

        self.project_list = Gtk.ListBox()
        self.build_log = Gtk.TextView()
        self.build_log.set_editable(False)
        self.build_log.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.chat_buf = Gtk.TextBuffer()
        self.chat_input = Gtk.Entry()
        self.status_label = Gtk.Label(xalign=0)

        self.window = Gtk.ApplicationWindow(application=self)
        self.window.set_title(PRODUCT_NAME)
        self.window.set_default_size(1360, 860)
        apply_window_icon(self.window)

        header = Gtk.HeaderBar(title=PRODUCT_NAME, subtitle=PRODUCT_TAGLINE)
        header.set_show_close_button(True)
        self.window.set_titlebar(header)

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.window.add(root)
        root.pack_start(self._build_nav(), False, False, 0)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.stack.add_titled(self._build_projects_page(), "projects", "Projects")
        self.stack.add_titled(self._build_build_page(), "build", "Build")
        self.stack.add_titled(
            build_assistant_page(
                product_name=PRODUCT_NAME,
                product_slug="crossforge-windows-studio",
                metadata_dir="wps",
                default_model=SETTINGS.default_model,
                on_status=self._set_status,
                on_connect=self._show_ai_connect,
            ),
            "assistant",
            "AI Connect",
        )
        self.stack.add_titled(
            build_ai_settings_page(
                product_name=PRODUCT_NAME,
                product_slug="crossforge-windows-studio",
                metadata_dir="wps",
                default_model=SETTINGS.default_model,
                on_saved=self._refresh_status,
                on_status=self._set_status,
            ),
            "settings",
            "Settings",
        )
        self.stack.add_titled(
            build_account_page(
                product_name=PRODUCT_NAME,
                product_slug=PRODUCT_SLUG,
                on_open_url=self._open_url,
                on_status=self._set_status,
                on_changed=self._refresh_status,
            ),
            "account",
            "Account",
        )
        self.stack.add_titled(
            build_legal_page(
                product_name=PRODUCT_NAME,
                on_open_url=self._open_url,
                on_manage_billing=self._open_billing_portal,
            ),
            "legal",
            "Legal",
        )
        root.pack_start(self.stack, True, True, 0)
        root.pack_end(self._build_chat_pane(), False, False, 0)

        self.window.connect("destroy", self._on_destroy)
        self.window.show_all()
        self._goto(None, "projects")
        self._refresh_projects()
        self._refresh_status()
        self._append_chat("system", f"{PRODUCT_NAME} ready.")
        self.window.present()
        maybe_show_wizard(self.window, on_complete=self._refresh_status)
        maybe_show_ai_connect_dialog(
            self.window,
            product_name=PRODUCT_NAME,
            product_slug="crossforge-windows-studio",
            metadata_dir="wps",
            default_model=SETTINGS.default_model,
            on_connected=self._refresh_status,
            on_status=self._set_status,
        )

    def _show_ai_connect(self) -> None:
        if not self.window:
            return
        show_ai_connect_dialog(
            self.window,
            product_name=PRODUCT_NAME,
            product_slug="crossforge-windows-studio",
            metadata_dir="wps",
            default_model=SETTINGS.default_model,
            on_connected=self._refresh_status,
            on_status=self._set_status,
        )

    def _on_destroy(self, *_: Any) -> None:
        def close() -> None:
            try:
                asyncio.run(ai_bridge.close_client())
            except Exception:
                pass

        threading.Thread(target=close, daemon=True).start()

    def _set_status(self, text: str) -> None:
        if self.status_label:
            self.status_label.set_text(text)

    def _open_url(self, url: str) -> None:
        from studio.ai_oauth import open_login_popup

        if open_login_popup(url, parent=self.window):
            self._set_status(f"Opened {url}")
        else:
            self._set_status(f"Could not open browser — copy: {url}")

    def _open_billing_portal(self) -> None:
        token = stored_license_token(PRODUCT_SLUG) or ""

        def worker() -> None:
            try:
                if token:
                    url = asyncio.run(billing_portal_url(token))
                else:
                    url = BILLING_PORTAL_URL
                GLib.idle_add(self._open_url, url)
            except Exception as exc:  # noqa: BLE001
                GLib.idle_add(self._open_url, BILLING_PORTAL_URL)
                GLib.idle_add(self._set_status, f"{exc} — opened billing help page.")

        threading.Thread(target=worker, daemon=True).start()

    def _build_nav(self) -> Gtk.Widget:
        nav = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        nav.set_size_request(220, -1)
        nav.get_style_context().add_class("sidebar")
        nav.set_margin_top(16)
        nav.set_margin_bottom(16)
        nav.set_margin_start(12)
        nav.set_margin_end(12)

        brand = build_brand_header(
            product_name=PRODUCT_NAME,
            tagline="Windows · Fluent · Avalonia",
        )
        nav.pack_start(brand, False, False, 0)

        self.sub_badge = Gtk.Label(xalign=0)
        self.sub_badge.get_style_context().add_class("label-muted")
        nav.pack_start(self.sub_badge, False, False, 4)

        for name, title in (
            ("projects", "Projects"),
            ("build", "Build & Publish"),
            ("assistant", "AI Connect"),
            ("settings", "Settings"),
            ("account", "Account"),
            ("legal", "Legal"),
        ):
            btn = Gtk.Button(label=title)
            btn.get_style_context().add_class("nav-btn")
            btn.connect("clicked", self._goto, name)
            self._nav_buttons[name] = btn
            nav.pack_start(btn, False, False, 0)

        self.status_label.set_line_wrap(True)
        self.status_label.get_style_context().add_class("label-muted")
        nav.pack_end(self.status_label, False, False, 0)
        return nav

    def _goto(self, _btn: Gtk.Button | None, name: str) -> None:
        assert self.stack is not None
        self.stack.set_visible_child_name(name)
        for key, btn in self._nav_buttons.items():
            ctx = btn.get_style_context()
            if key == name:
                ctx.add_class("active")
            else:
                ctx.remove_class("active")

    def _build_projects_page(self) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        page.set_margin_top(24)
        page.set_margin_bottom(24)
        page.set_margin_start(28)
        page.set_margin_end(28)

        title = Gtk.Label(xalign=0)
        title.set_markup("<span size='xx-large' weight='bold'>Projects</span>")
        hint = Gtk.Label(
            label="Create Windows 11-style apps, design in the visual editor, and ship win-x64 / win-arm64 builds from Linux.",
            xalign=0,
            wrap=True,
        )
        hint.get_style_context().add_class("label-muted")
        page.pack_start(title, False, False, 0)
        page.pack_start(hint, False, False, 0)

        form = Gtk.Grid(column_spacing=12, row_spacing=8)
        self.name_entry.set_placeholder_text("MyWindowsApp")
        self.label_entry.set_text("My Windows App")
        templates = projects.list_templates() or ["avalonia-blank"]
        for t in templates:
            self.template_combo.append_text(t)
        self.template_combo.set_active(0)
        form.attach(Gtk.Label(label="Name", xalign=0), 0, 0, 1, 1)
        form.attach(self.name_entry, 1, 0, 1, 1)
        form.attach(Gtk.Label(label="App label", xalign=0), 0, 1, 1, 1)
        form.attach(self.label_entry, 1, 1, 1, 1)
        form.attach(Gtk.Label(label="Template", xalign=0), 0, 2, 1, 1)
        form.attach(self.template_combo, 1, 2, 1, 1)
        page.pack_start(form, False, False, 0)

        create = Gtk.Button(label="Create project")
        create.get_style_context().add_class("primary")
        create.connect("clicked", self._on_create_project)
        page.pack_start(create, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.add(self.project_list)
        page.pack_start(scroll, True, True, 0)
        self.project_list.connect("row-selected", self._on_project_selected)
        return page

    def _build_build_page(self) -> Gtk.Widget:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        page.set_margin_top(24)
        page.set_margin_bottom(24)
        page.set_margin_start(28)
        page.set_margin_end(28)
        title = Gtk.Label(xalign=0)
        title.set_markup("<span size='xx-large' weight='bold'>Build &amp; Publish</span>")
        page.pack_start(title, False, False, 0)

        bar = Gtk.Box(spacing=8)
        for label, task in (("Build debug/release", "build"), ("Publish release", "publish")):
            btn = Gtk.Button(label=label)
            if task == "build":
                btn.get_style_context().add_class("primary")
            btn.connect("clicked", lambda _b, t=task: self._run_build(t))
            bar.pack_start(btn, False, False, 0)
        page.pack_start(bar, False, False, 0)

        setup_btn = Gtk.Button(label="Run setup / repair wizard")
        setup_btn.get_style_context().add_class("primary")
        setup_btn.connect(
            "clicked", lambda *_: maybe_show_wizard(self.window, on_complete=self._refresh_status)
        )
        page.pack_start(setup_btn, False, False, 0)

        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.add(self.build_log)
        page.pack_start(scroll, True, True, 0)
        return page

    def _build_chat_pane(self) -> Gtk.Widget:
        pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        pane.set_size_request(340, -1)
        pane.get_style_context().add_class("chat-pane")
        pane.set_margin_top(12)
        pane.set_margin_bottom(12)
        pane.set_margin_end(12)

        head = Gtk.Label(xalign=0)
        head.set_markup("<span weight='bold'>Built-in AI chat</span>")
        sub = Gtk.Label(
            label="Attach images, mockups, or docs so the AI sees your vision.",
            xalign=0,
            wrap=True,
        )
        sub.get_style_context().add_class("label-muted")
        pane.pack_start(head, False, False, 0)
        pane.pack_start(sub, False, False, 0)

        view = Gtk.TextView(buffer=self.chat_buf)
        view.set_editable(False)
        view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.add(view)
        pane.pack_start(scroll, True, True, 0)

        self.chat_input.set_placeholder_text("Describe a Fluent page, settings panel, or fix…")
        self.chat_input.connect("activate", self._on_chat)
        pane.pack_start(self.chat_input, False, False, 0)

        self._attach_label = Gtk.Label(label="", xalign=0, wrap=True)
        self._attach_label.get_style_context().add_class("label-muted")
        pane.pack_start(self._attach_label, False, False, 0)

        row = Gtk.Box(spacing=8)
        attach = Gtk.Button(label="Attach file…")
        attach.connect("clicked", self._on_attach_file)
        send = Gtk.Button(label="Send")
        send.get_style_context().add_class("primary")
        send.connect("clicked", lambda *_: self._on_chat(self.chat_input))
        row.pack_start(attach, False, False, 0)
        row.pack_start(send, False, False, 0)
        pane.pack_start(row, False, False, 0)
        return pane

    def _refresh_attach_label(self) -> None:
        if not self._attach_label:
            return
        if not self._pending_attachments:
            self._attach_label.set_text("")
            return
        self._attach_label.set_text(
            "Attached: " + ", ".join(a["name"] for a in self._pending_attachments)
        )

    def _on_attach_file(self, _btn: Gtk.Button) -> None:
        dialog = Gtk.FileChooserDialog(
            title="Attach image, video, or document",
            transient_for=self.window,
            action=Gtk.FileChooserAction.OPEN,
        )
        dialog.add_buttons(
            Gtk.STOCK_CANCEL,
            Gtk.ResponseType.CANCEL,
            Gtk.STOCK_OPEN,
            Gtk.ResponseType.OK,
        )
        filt = Gtk.FileFilter()
        filt.set_name("Images, video, documents")
        for ext in (
            "*.png",
            "*.jpg",
            "*.jpeg",
            "*.gif",
            "*.webp",
            "*.pdf",
            "*.md",
            "*.txt",
            "*.mp4",
            "*.webm",
            "*.json",
            "*.csv",
        ):
            filt.add_pattern(ext)
        dialog.add_filter(filt)
        dialog.add_filter(Gtk.FileFilter())  # all files
        if dialog.run() != Gtk.ResponseType.OK:
            dialog.destroy()
            return
        path = dialog.get_filename()
        dialog.destroy()
        if not path:
            return
        cwd = None
        if self.active_project:
            try:
                cwd = projects.get_project(self.active_project).path
            except FileNotFoundError:
                pass
        result = save_upload_path(path=path, project_cwd=cwd)
        if result.get("status") != "ok":
            self._append_chat("system", str(result.get("output") or "Attach failed"))
            return
        att = result["attachment"]
        self._pending_attachments.append({"id": att["id"], "name": att["name"]})
        self._refresh_attach_label()
        self._append_chat("system", f"Attached {att['name']} ({att['kind']})")

    def _open_account(self) -> None:
        self._goto(None, "account")

    def _prompt_upgrade(self, feature: str, exc: LicenseError | None = None) -> None:
        ent = exc.entitlement if exc else None
        show_upgrade_dialog(
            self.window,
            feature=feature,
            entitlement=ent,
            on_subscribe=self._open_account,
            on_open_account=self._open_account,
        )

    def _refresh_status(self) -> None:
        ai = load_ai_settings(
            product_name=PRODUCT_NAME,
            product_slug=PRODUCT_SLUG,
            metadata_dir="wps",
            default_model=SETTINGS.default_model,
        )
        proj = self.active_project or "none selected"
        sub_line = "Subscription: checking…"

        def worker() -> None:
            try:
                ent = current_entitlement_sync()
                if ent.allows_premium():
                    if ent.tier.value == "trial":
                        line = f"Trial — {ent.message}"
                    else:
                        line = f"Pro — {ent.plan or 'active'}"
                else:
                    line = "Subscribe — Account tab"
            except Exception:
                line = "Subscription: unknown"

            def apply() -> None:
                if self.sub_badge:
                    self.sub_badge.set_text(line)
                self._set_status(
                    f"Project: {proj}\n"
                    f"Plan: {line}\n"
                    f"AI: {ai.provider_label()} ({'ready' if ai.configured() else 'configure in Settings'})\n"
                    f"API: http://{SETTINGS.host}:{SETTINGS.port}/docs"
                )

            GLib.idle_add(apply)

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_projects(self) -> None:
        assert self.project_list is not None
        for child in list(self.project_list.get_children()):
            self.project_list.remove(child)
        for info in projects.list_projects():
            row = Gtk.ListBoxRow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            box.set_margin_top(10)
            box.set_margin_bottom(10)
            box.set_margin_start(8)
            box.set_margin_end(8)
            box.pack_start(Gtk.Label(label=info.app_label, xalign=0), False, False, 0)
            sub = Gtk.Label(label=f"{info.template} · {info.name}", xalign=0)
            sub.get_style_context().add_class("label-muted")
            box.pack_start(sub, False, False, 0)
            row.add(box)
            row._wps_name = info.name  # type: ignore[attr-defined]
            self.project_list.add(row)
        self.project_list.show_all()

    def _on_project_selected(self, _lb: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if not row:
            return
        name = getattr(row, "_wps_name", None)
        self.active_project = name
        self._refresh_status()

    def _on_create_project(self, *_: Any) -> None:
        name = self.name_entry.get_text().strip()
        if not name:
            return
        try:
            projects.create_project(
                ProjectCreate(
                    name=name,
                    template=self.template_combo.get_active_text() or "avalonia-blank",
                    app_label=self.label_entry.get_text().strip() or "My Windows App",
                )
            )
            self._refresh_projects()
            self._set_status(f"Created project {name}")
        except LicenseError as exc:
            self._prompt_upgrade("unlimited_projects", exc)
        except Exception as exc:
            self._set_status(f"Create failed: {exc}")

    def _run_build(self, task: str) -> None:
        name = self.active_project or (None if task != "publish" else "DISK")
        if not name:
            self._log_build("Select a project first.")
            return
        self._log_build(f"{task} {name}…")

        def work() -> None:
            try:
                result = build_service.run_build_sync(name, task=task, rid=SETTINGS.default_rid)
                _idle(lambda: self._log_build(str(result.get("output") or result)))
            except LicenseError as exc:
                feature = "publish_release" if task == "publish" else "cross_compile_build"
                _idle(lambda: self._prompt_upgrade(feature, exc))

        threading.Thread(target=work, daemon=True).start()

    def _log_build(self, text: str) -> None:
        if self.build_log:
            buf = self.build_log.get_buffer()
            buf.insert(buf.get_end_iter(), text.rstrip() + "\n")

    def _on_chat(self, entry: Gtk.Entry) -> None:
        msg = entry.get_text().strip()
        if not msg:
            return
        entry.set_text("")
        if self._pending_attachments:
            msg = f"{msg}\n[{len(self._pending_attachments)} attachment(s) included]"
        self._append_chat("you", msg)
        cwd = None
        if self.active_project:
            try:
                cwd = projects.get_project(self.active_project).path
            except FileNotFoundError:
                pass
        attachment_ids = [a["id"] for a in self._pending_attachments]
        self._pending_attachments.clear()
        _idle(self._refresh_attach_label)

        def work() -> None:
            async def run() -> None:
                try:
                    async for ev in ai_bridge.stream_chat(msg, cwd, attachment_ids=attachment_ids):
                        text = ev.get("text") or ""
                        if text:
                            if ev.get("type") == "error" and "subscription" in text.lower():
                                _idle(lambda: self._prompt_upgrade("ai_assistant_connect"))
                            _idle(lambda t=text: self._append_chat("assistant", t))
                except LicenseError as exc:
                    _idle(lambda: self._prompt_upgrade("ai_assistant_connect", exc))

            asyncio.run(run())

        threading.Thread(target=work, daemon=True).start()

    def _append_chat(self, role: str, text: str) -> None:
        if not self.chat_buf:
            return
        prefix = {"you": "You", "assistant": "AI", "system": "Builder"}.get(role, role)
        self.chat_buf.insert(self.chat_buf.get_end_iter(), f"{prefix}: {text.rstrip()}\n")


def main() -> None:
    app = CrossForgeWindowsApp()
    app.run(None)


if __name__ == "__main__":
    main()
