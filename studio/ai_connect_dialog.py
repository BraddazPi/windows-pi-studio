"""ChatGPT-style modal to connect built-in AI providers."""

from __future__ import annotations

import asyncio
import threading
from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from studio.ai_connect_flow import (
    DEFAULT_MODELS,
    PROVIDER_BUTTONS,
    discover_lmstudio,
    discover_ollama,
    validate_and_complete_sync,
)
from studio.ai_config import AIProvider, load_ai_settings
from studio.ai_catalog import AGENT_IDS, LOCAL_IDS, provider_spec
from studio.ai_oauth import (
    existing_key_for,
    existing_cursor_sdk_key,
    open_login_popup,
    poll_browser_login,
    start_browser_login,
)


def show_ai_connect_dialog(
    parent: Gtk.Window,
    *,
    product_name: str,
    product_slug: str,
    metadata_dir: str,
    default_model: str,
    on_connected: Callable[[], None] | None = None,
    on_status: Callable[[str], None] | None = None,
) -> None:
    settings = load_ai_settings(
        product_name=product_name,
        product_slug=product_slug,
        metadata_dir=metadata_dir,
        default_model=default_model,
    )

    dialog = Gtk.Dialog(
        title="Log in or sign up",
        transient_for=parent,
        modal=True,
        destroy_with_parent=True,
    )
    dialog.set_default_size(440, 560)
    dialog.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
    content = dialog.get_content_area()
    content.set_margin_top(20)
    content.set_margin_bottom(12)
    content.set_margin_start(24)
    content.set_margin_end(24)
    content.set_spacing(10)

    stack = Gtk.Stack()
    stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
    content.pack_start(stack, True, True, 0)

    pick_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    title = Gtk.Label(xalign=0)
    title.set_markup("<span size='large' weight='bold'>Log in or sign up</span>")
    sub = Gtk.Label(
        label="You'll get smarter responses and can upload files, images, and more.",
        xalign=0,
        wrap=True,
    )
    sub.get_style_context().add_class("label-muted")
    pick_box.pack_start(title, False, False, 0)
    pick_box.pack_start(sub, False, False, 0)
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_min_content_height(360)
    provider_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    scroll.add(provider_box)
    pick_box.pack_start(scroll, True, True, 0)
    stack.add_named(pick_box, "pick")

    key_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    key_title = Gtk.Label(xalign=0)
    key_title.set_markup("<span size='large' weight='bold'>Sign in</span>")
    key_hint = Gtk.Label(xalign=0, wrap=True)
    key_hint.get_style_context().add_class("label-muted")
    steps_lbl = Gtk.Label(xalign=0, wrap=True)
    steps_lbl.set_line_wrap(True)
    steps_lbl.get_style_context().add_class("label-muted")
    key_entry = Gtk.Entry()
    key_entry.set_visibility(False)
    key_entry.set_placeholder_text("Paste Console API key if asked")
    key_entry.set_input_purpose(Gtk.InputPurpose.PASSWORD)
    model_entry = Gtk.Entry()
    model_entry.set_placeholder_text("Model (optional)")
    status_lbl = Gtk.Label(xalign=0, wrap=True)
    status_lbl.get_style_context().add_class("label-muted")
    open_btn = Gtk.Button(label="Open sign-in window")
    keys_btn = Gtk.Button(label="Open API keys page")
    keys_btn.get_style_context().add_class("primary")
    paste_btn = Gtk.Button(label="Paste from clipboard")

    key_box.pack_start(key_title, False, False, 0)
    key_box.pack_start(key_hint, False, False, 0)
    key_box.pack_start(steps_lbl, False, False, 0)
    key_box.pack_start(open_btn, False, False, 0)
    key_box.pack_start(keys_btn, False, False, 0)
    key_box.pack_start(key_entry, False, False, 0)
    key_box.pack_start(paste_btn, False, False, 0)
    key_box.pack_start(model_entry, False, False, 0)
    key_box.pack_start(status_lbl, False, False, 0)
    stack.add_named(key_box, "key")

    state: dict[str, object] = {
        "provider": "",
        "busy": False,
        "session_id": "",
        "login_url": "",
        "keys_url": "",
        "poll_env": False,
    }
    _DONE = Gtk.ResponseType.APPLY

    def set_busy(busy: bool) -> None:
        state["busy"] = busy
        continue_btn.set_sensitive(not busy)
        open_btn.set_sensitive(not busy)
        keys_btn.set_sensitive(not busy)
        paste_btn.set_sensitive(not busy)

    def finish(message: str) -> None:
        state["poll_env"] = False
        if on_status:
            on_status(message)
        if on_connected:
            on_connected()
        dialog.response(_DONE)

    def _resolve_login_url() -> str:
        url = str(state.get("login_url") or "")
        if url:
            return url
        pid = str(state.get("provider") or "")
        if not pid:
            return ""
        started = start_browser_login(pid, open_browser=False)
        url = str(started.get("login_url") or "")
        if url:
            state["login_url"] = url
        return url

    def open_signup(_w: Gtk.Widget | None = None) -> None:
        url = _resolve_login_url()
        if not url:
            status_lbl.set_text("No sign-in URL for this provider.")
            return
        if not open_login_popup(url, parent=dialog):
            status_lbl.set_text(f"Could not open browser. Copy this URL: {url}")

    def open_keys(_w: Gtk.Widget | None = None) -> None:
        url = str(state.get("keys_url") or "")
        if not url:
            status_lbl.set_text("No API keys page for this provider.")
            return
        if open_login_popup(url, parent=dialog):
            status_lbl.set_text("API keys page opened — create a key, copy it, paste below.")
        else:
            status_lbl.set_text(f"Could not open browser. Copy this URL: {url}")

    def paste_clipboard(_w: Gtk.Widget | None = None) -> None:
        clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        text = (clip.wait_for_text() or "").strip()
        if not text:
            status_lbl.set_text("Clipboard is empty — copy your API key first.")
            return
        key_entry.set_text(text)
        status_lbl.set_text("Key pasted from clipboard. Click Continue to verify.")

    open_btn.connect("clicked", open_signup)
    keys_btn.connect("clicked", open_keys)
    paste_btn.connect("clicked", paste_clipboard)

    def poll_env_key(pid: str) -> None:
        state["poll_env"] = True

        def worker() -> None:
            for _ in range(45):
                if not state.get("poll_env"):
                    return
                found = existing_key_for(pid)
                if found:
                    GLib.idle_add(key_entry.set_text, found)
                    GLib.idle_add(
                        status_lbl.set_text,
                        "Found a key already on this machine — click Continue.",
                    )
                    return
                import time

                time.sleep(2)

        threading.Thread(target=worker, daemon=True).start()

    def save_provider(pid: str, api_key: str = "", model: str = "") -> None:
        set_busy(True)
        status_lbl.set_text("Connecting…")

        def worker() -> None:
            saved = validate_and_complete_sync(
                product_name=product_name,
                product_slug=product_slug,
                metadata_dir=metadata_dir,
                default_model=default_model,
                provider=pid,
                api_key=api_key,
                model=model or DEFAULT_MODELS.get(pid, settings.model),
            )
            if saved.get("status") == "ok":
                GLib.idle_add(finish, str(saved.get("message") or "Connected."))
            else:
                GLib.idle_add(set_busy, False)
                GLib.idle_add(key_entry.set_visible, True)
                GLib.idle_add(
                    status_lbl.set_text,
                    str(saved.get("output") or "Could not connect")
                    + " — open the API keys page and try a fresh key.",
                )

        threading.Thread(target=worker, daemon=True).start()

    def poll_cursor(session_id: str) -> None:
        def worker() -> None:
            async def run() -> None:
                for _ in range(90):
                    polled = await poll_browser_login(session_id)
                    status = polled.get("status")
                    if status == "ok":
                        GLib.idle_add(
                            save_provider,
                            "cursor",
                            str(polled.get("api_key") or ""),
                            DEFAULT_MODELS["cursor"],
                        )
                        return
                    if status == "error":
                        GLib.idle_add(set_busy, False)
                        GLib.idle_add(key_entry.set_visible, True)
                        GLib.idle_add(
                            status_lbl.set_text,
                            str(polled.get("output") or "Cursor sign-in failed"),
                        )
                        return
                    GLib.idle_add(status_lbl.set_text, "Waiting for you to finish signing in…")
                    await asyncio.sleep(2)
                GLib.idle_add(set_busy, False)
                GLib.idle_add(status_lbl.set_text, "Sign-in timed out. Open the window again.")

            asyncio.run(run())

        threading.Thread(target=worker, daemon=True).start()

    def show_signin(pid: str) -> None:
        labels = {b["id"]: b["label"] for b in PROVIDER_BUTTONS}
        started = start_browser_login(pid)
        state["session_id"] = started.get("session_id", "")
        state["login_url"] = started.get("login_url", "")
        state["keys_url"] = started.get("keys_url", "")
        state["poll_env"] = False
        assist = started.get("key_assist") or {}
        needs_key = bool(started.get("needs_console_key", False))
        if pid in AGENT_IDS:
            needs_key = False

        if assist and needs_key:
            key_title.set_text(str(assist.get("title") or f"Connect {labels.get(pid, pid)}"))
            key_hint.set_text(str(assist.get("hint") or ""))
            steps_lbl.set_text(str(assist.get("steps_text") or ""))
            steps_lbl.set_visible(True)
            key_entry.set_placeholder_text(str(assist.get("placeholder") or "Paste API key here"))
            keys_btn.set_label(str(assist.get("keys_button") or "Open API keys page"))
            keys_btn.set_visible(bool(assist.get("keys_url") or state["keys_url"]))
            paste_btn.set_visible(True)
            open_btn.set_label("Open sign-in window again")
            # After login popup, open keys page a moment later so the path is obvious.
            keys_url = str(assist.get("keys_url") or state["keys_url"] or "")
            if keys_url:
                GLib.timeout_add(
                    1800,
                    lambda u=keys_url: (open_login_popup(u, parent=dialog), False)[1],
                )
            poll_env_key(pid)
            status_lbl.set_text(
                "We opened sign-in. Next we open the API keys page so you can copy a key."
            )
        else:
            key_title.set_text(str(labels.get(pid, pid)).replace("Continue with ", "Sign in to "))
            key_hint.set_text(
                str(
                    started.get("message")
                    or "A sign-in window opened. Use Google, Apple, GitHub, or email."
                )
            )
            steps_lbl.set_text("")
            steps_lbl.set_visible(False)
            keys_btn.set_visible(False)
            paste_btn.set_visible(False)
            open_btn.set_label("Open sign-in window again")
            status_lbl.set_text(str(started.get("message") or ""))

        model_entry.set_text(DEFAULT_MODELS.get(pid, settings.model))
        open_btn.set_visible(bool(started.get("login_url")))
        key_entry.set_visible(needs_key)
        model_entry.set_visible(False)  # keep advanced model out of the guided path
        stack.set_visible_child_name("key")

        if started.get("already_signed_in") and pid == "cursor":
            save_provider("cursor", existing_cursor_sdk_key(), DEFAULT_MODELS["cursor"])
            return
        if started.get("already_signed_in") and not needs_key and started.get("kind") == "api":
            save_provider(pid, existing_key_for(pid), DEFAULT_MODELS.get(pid, ""))
            return
        if pid == "cursor":
            key_entry.set_visible(False)
            model_entry.set_visible(False)
            steps_lbl.set_visible(False)
            keys_btn.set_visible(False)
            paste_btn.set_visible(False)
            status_lbl.set_text("Finish signing in to Cursor…")
            if started.get("session_id"):
                poll_cursor(str(started["session_id"]))
            return
        if pid in AGENT_IDS:
            status_lbl.set_text("Sign in, then click Continue.")
            return
        if needs_key and not key_entry.get_text().strip():
            found = existing_key_for(pid)
            if found:
                key_entry.set_text(found)
                status_lbl.set_text("Found a key on this machine — click Continue.")

    def on_provider(_btn: Gtk.Button, pid: str) -> None:
        if state["busy"]:
            return
        state["provider"] = pid
        status_lbl.set_text("")
        if pid == "external":
            validate_and_complete_sync(
                product_name=product_name,
                product_slug=product_slug,
                metadata_dir=metadata_dir,
                default_model=default_model,
                provider="external",
            )
            finish("Any assistant can use AI Connect — copy the prompt.")
            return
        if pid in LOCAL_IDS:
            stack.set_visible_child_name("key")
            key_title.set_text(f"Connecting to {pid}")
            key_hint.set_text("Looking on this machine…")
            key_entry.set_visible(False)
            model_entry.set_visible(False)
            open_btn.set_visible(False)
            set_busy(True)

            def worker() -> None:
                if pid == "ollama":
                    result = asyncio.run(discover_ollama())
                else:
                    result = asyncio.run(discover_lmstudio())
                if result.get("status") != "ok":
                    GLib.idle_add(set_busy, False)
                    GLib.idle_add(status_lbl.set_text, str(result.get("output") or "Not found"))
                    return
                saved = validate_and_complete_sync(
                    product_name=product_name,
                    product_slug=product_slug,
                    metadata_dir=metadata_dir,
                    default_model=default_model,
                    provider=pid,
                    base_url=result["base_url"],
                    model=result["default_model"],
                )
                if saved.get("status") == "ok":
                    GLib.idle_add(finish, str(saved.get("message") or "Connected."))
                else:
                    GLib.idle_add(set_busy, False)
                    GLib.idle_add(status_lbl.set_text, str(saved.get("output") or "Connect failed"))

            threading.Thread(target=worker, daemon=True).start()
            return
        show_signin(pid)

    last_group = ""
    for btn in PROVIDER_BUTTONS:
        group = str(btn.get("group") or "")
        if group and group != last_group:
            last_group = group
            hdr = Gtk.Label(label=group, xalign=0)
            hdr.set_markup(f"<span weight='bold' size='small'>{group}</span>")
            provider_box.pack_start(hdr, False, False, 0)
        row = Gtk.Button()
        row.set_relief(Gtk.ReliefStyle.NONE)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        inner.set_margin_top(10)
        inner.set_margin_bottom(10)
        inner.set_margin_start(12)
        inner.set_margin_end(12)
        lbl = Gtk.Label(label=str(btn["label"]), xalign=0)
        hint = Gtk.Label(label=str(btn["hint"]), xalign=0)
        hint.get_style_context().add_class("label-muted")
        hint.set_line_wrap(True)
        inner.pack_start(lbl, False, False, 0)
        inner.pack_start(hint, False, False, 0)
        row.add(inner)
        row.connect("clicked", on_provider, btn["id"])
        provider_box.pack_start(row, False, False, 0)

    def submit_key(_w: Gtk.Widget | None = None) -> None:
        if state["busy"]:
            return
        pid = str(state["provider"])
        if not pid or pid in LOCAL_IDS:
            stack.set_visible_child_name("pick")
            return
        if pid == "cursor":
            sid = str(state.get("session_id") or "")
            if sid:
                poll_cursor(sid)
            return
        if pid in AGENT_IDS:
            save_provider(pid, api_key="", model="")
            return
        pasted = key_entry.get_text().strip() or existing_key_for(pid)
        if not pasted:
            status_lbl.set_text(
                "Paste your API key first — or click Open API keys page to create one."
            )
            keys_btn.set_visible(True)
            return
        save_provider(pid, api_key=pasted, model=model_entry.get_text().strip())

    dialog.add_button("Back", Gtk.ResponseType.CANCEL)
    continue_btn = dialog.add_button("Continue", Gtk.ResponseType.OK)
    continue_btn.get_style_context().add_class("primary")
    dialog.add_button("Skip for now", Gtk.ResponseType.REJECT)

    dialog.show_all()
    stack.set_visible_child_name("pick")
    while True:
        response = dialog.run()
        if response in (_DONE, Gtk.ResponseType.REJECT):
            break
        if response == Gtk.ResponseType.CANCEL:
            if stack.get_visible_child_name() == "key":
                state["poll_env"] = False
                stack.set_visible_child_name("pick")
                continue
            break
        if response == Gtk.ResponseType.OK:
            if stack.get_visible_child_name() == "key" and state["provider"] not in LOCAL_IDS:
                submit_key(None)
                continue
            break
    dialog.destroy()


def maybe_show_ai_connect_dialog(
    parent: Gtk.Window,
    *,
    product_name: str,
    product_slug: str,
    metadata_dir: str,
    default_model: str,
    on_connected: Callable[[], None] | None = None,
    on_status: Callable[[str], None] | None = None,
) -> None:
    from studio.config import SETTINGS

    flag = SETTINGS.projects_dir / ".crossforge" / "ai_connect_seen"
    settings = load_ai_settings(
        product_name=product_name,
        product_slug=product_slug,
        metadata_dir=metadata_dir,
        default_model=default_model,
    )
    if flag.is_file():
        return
    if settings.configured() and settings.provider != AIProvider.external:
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text("1", encoding="utf-8")
        return

    def wrapped() -> None:
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text("1", encoding="utf-8")
        if on_connected:
            on_connected()

    GLib.timeout_add(
        400,
        lambda: show_ai_connect_dialog(
            parent,
            product_name=product_name,
            product_slug=product_slug,
            metadata_dir=metadata_dir,
            default_model=default_model,
            on_connected=wrapped,
            on_status=on_status,
        )
        or False,
    )
