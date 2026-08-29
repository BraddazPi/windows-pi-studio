"""Reusable GTK pages: AI Connect + Settings + Account."""

from __future__ import annotations

import asyncio
import threading
from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from studio.ai_config import AIProvider, AISettings, load_ai_settings, save_ai_settings_to_env
from studio.ai_connect_flow import PROVIDER_BUTTONS
from studio.assistant_connect import connect_manifest
from studio.legal_info import BILLING_PORTAL_URL, legal_manifest
from studio.licensing import (
    ActivateRequest,
    CheckoutRequest,
    activate_license,
    billing_portal_url,
    create_checkout,
)
from studio.licensing.store import stored_license_token
from studio.licensing.routes import subscription_payload
from studio.licensing.plans import BUNDLE_SLUG, PLANS


def copy_to_clipboard(text: str) -> None:
    clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    clip.set_text(text, -1)
    clip.store()


def build_assistant_page(
    *,
    product_name: str,
    product_slug: str,
    metadata_dir: str,
    default_model: str,
    on_status: Callable[[str], None] | None = None,
    on_connect: Callable[[], None] | None = None,
) -> Gtk.Widget:
    settings = load_ai_settings(
        product_name=product_name,
        product_slug=product_slug,
        metadata_dir=metadata_dir,
        default_model=default_model,
    )
    manifest = connect_manifest(settings)
    page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    page.set_margin_top(20)
    page.set_margin_bottom(20)
    page.set_margin_start(24)
    page.set_margin_end(24)

    title = Gtk.Label(xalign=0)
    title.set_markup("<span size='xx-large' weight='bold'>AI Connect</span>")
    hint = Gtk.Label(
        label=(
            "Use any AI programming assistant — Cursor, Claude Code, Copilot, Windsurf, "
            "Aider, Continue, or your own agent. Copy the prompt below or share the API URL."
        ),
        xalign=0,
        wrap=True,
    )
    hint.get_style_context().add_class("label-muted")
    page.pack_start(title, False, False, 0)
    page.pack_start(hint, False, False, 0)

    connect_btn = Gtk.Button(label="Connect your AI assistant…")
    connect_btn.get_style_context().add_class("primary")
    if on_connect:
        connect_btn.connect("clicked", lambda *_: on_connect())
    page.pack_start(connect_btn, False, False, 0)

    grid = Gtk.Grid(column_spacing=12, row_spacing=6)
    rows = [
        ("API base", manifest["api_base"]),
        ("OpenAPI", manifest["openapi_url"]),
        ("Docs", manifest["docs_url"]),
        ("Projects", manifest["projects_dir"]),
    ]
    for i, (label, value) in enumerate(rows):
        grid.attach(Gtk.Label(label=label, xalign=0), 0, i, 1, 1)
        entry = Gtk.Entry()
        entry.set_text(value)
        entry.set_editable(False)
        grid.attach(entry, 1, i, 1, 1)
    page.pack_start(grid, False, False, 0)

    prompt_view = Gtk.TextView()
    prompt_view.set_editable(False)
    prompt_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    prompt_view.get_buffer().set_text(manifest["prompt_for_assistant"])
    scroll = Gtk.ScrolledWindow()
    scroll.set_min_content_height(220)
    scroll.add(prompt_view)
    page.pack_start(scroll, True, True, 0)

    bar = Gtk.Box(spacing=8)
    copy_prompt = Gtk.Button(label="Copy assistant prompt")
    copy_prompt.get_style_context().add_class("primary")
    copy_prompt.connect(
        "clicked",
        lambda *_: (
            copy_to_clipboard(manifest["prompt_for_assistant"]),
            on_status and on_status("Prompt copied — paste into your AI assistant."),
        ),
    )
    copy_api = Gtk.Button(label="Copy API URL")
    copy_api.connect(
        "clicked",
        lambda *_: (
            copy_to_clipboard(manifest["api_base"]),
            on_status and on_status("API URL copied."),
        ),
    )
    bar.pack_start(copy_prompt, False, False, 0)
    bar.pack_start(copy_api, False, False, 0)
    page.pack_start(bar, False, False, 0)
    return page


def build_ai_settings_page(
    *,
    product_name: str,
    product_slug: str,
    metadata_dir: str,
    default_model: str,
    on_saved: Callable[[], None] | None = None,
    on_status: Callable[[str], None] | None = None,
) -> Gtk.Widget:
    settings = load_ai_settings(
        product_name=product_name,
        product_slug=product_slug,
        metadata_dir=metadata_dir,
        default_model=default_model,
    )
    page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    page.set_margin_top(20)
    page.set_margin_bottom(20)
    page.set_margin_start(24)
    page.set_margin_end(24)

    title = Gtk.Label(xalign=0)
    title.set_markup("<span size='xx-large' weight='bold'>Settings</span>")
    sub = Gtk.Label(
        label="Configure built-in chat or stay in External mode and use AI Connect only.",
        xalign=0,
        wrap=True,
    )
    sub.get_style_context().add_class("label-muted")
    page.pack_start(title, False, False, 0)
    page.pack_start(sub, False, False, 0)

    form = Gtk.Grid(column_spacing=10, row_spacing=8)
    provider = Gtk.ComboBoxText()
    labels = {b["id"]: b["label"] for b in PROVIDER_BUTTONS}
    order = [b["id"] for b in PROVIDER_BUTTONS]
    for pid in order:
        provider.append(pid, labels[pid])
    active = order.index(settings.provider.value) if settings.provider.value in order else 0
    provider.set_active(active)

    key_entry = Gtk.Entry()
    key_entry.set_text(settings.api_key)
    key_entry.set_visibility(False)
    base_entry = Gtk.Entry()
    base_entry.set_text(settings.base_url)
    model_entry = Gtk.Entry()
    model_entry.set_text(settings.model)

    form.attach(Gtk.Label(label="Provider", xalign=0), 0, 0, 1, 1)
    form.attach(provider, 1, 0, 1, 1)
    form.attach(Gtk.Label(label="API key", xalign=0), 0, 1, 1, 1)
    form.attach(key_entry, 1, 1, 1, 1)
    form.attach(Gtk.Label(label="Base URL", xalign=0), 0, 2, 1, 1)
    form.attach(base_entry, 1, 2, 1, 1)
    form.attach(Gtk.Label(label="Model", xalign=0), 0, 3, 1, 1)
    form.attach(model_entry, 1, 3, 1, 1)
    page.pack_start(form, False, False, 0)

    def save(_btn: Gtk.Button) -> None:
        try:
            pid = provider.get_active_id() or "openai"
            new = AISettings(
                provider=AIProvider(pid),
                api_key=key_entry.get_text().strip(),
                base_url=base_entry.get_text().strip(),
                model=model_entry.get_text().strip(),
                host=settings.host,
                port=settings.port,
                projects_dir=settings.projects_dir,
                product_name=product_name,
                product_slug=product_slug,
                metadata_dir=metadata_dir,
            )
            save_ai_settings_to_env(new)
        except (ValueError, OSError) as exc:
            if on_status:
                on_status(f"Save failed: {exc}")
            return
        if on_status:
            on_status(f"Saved — {new.provider_label()}")
        if on_saved:
            on_saved()

    save_btn = Gtk.Button(label="Save AI settings")
    save_btn.get_style_context().add_class("primary")
    save_btn.connect("clicked", save)
    page.pack_start(save_btn, False, False, 0)
    return page


def build_account_page(
    *,
    product_name: str,
    product_slug: str,
    on_open_url: Callable[[str], None] | None = None,
    on_status: Callable[[str], None] | None = None,
    on_changed: Callable[[], None] | None = None,
) -> Gtk.Widget:
    page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    page.set_margin_top(20)
    page.set_margin_bottom(20)
    page.set_margin_start(24)
    page.set_margin_end(24)

    title = Gtk.Label(xalign=0)
    title.set_markup("<span size='xx-large' weight='bold'>Account</span>")
    sub = Gtk.Label(
        label="Trial, subscription, and billing for premium build, publish, and AI features.",
        xalign=0,
        wrap=True,
    )
    sub.get_style_context().add_class("label-muted")
    page.pack_start(title, False, False, 0)
    page.pack_start(sub, False, False, 0)

    plans_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    for plan in PLANS:
        card = Gtk.Frame(label=str(plan["name"]))
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin=8)
        price = Gtk.Label(label=str(plan["price"]), xalign=0)
        price.set_markup(f"<span size='large' weight='bold'>{plan['price']}</span>")
        inner.pack_start(price, False, False, 0)
        tag = Gtk.Label(label=str(plan.get("tagline", "")), xalign=0, wrap=True)
        tag.get_style_context().add_class("label-muted")
        inner.pack_start(tag, False, False, 0)
        for feat in plan.get("features", [])[:4]:
            inner.pack_start(Gtk.Label(label=f"• {feat}", xalign=0), False, False, 0)
        card.add(inner)
        plans_box.pack_start(card, True, True, 0)
    page.pack_start(plans_box, False, False, 0)

    compare = Gtk.Label(xalign=0, wrap=True)
    compare.set_text(
        "Free: browse projects only. Pro: build, publish, designer, and AI. "
        "All Builders bundle unlocks Windows, Android, and macOS with one token."
    )
    compare.get_style_context().add_class("label-muted")
    page.pack_start(compare, False, False, 0)

    status_lbl = Gtk.Label(xalign=0, wrap=True)
    status_lbl.set_text("Loading subscription status…")
    page.pack_start(status_lbl, False, False, 0)

    tier_lbl = Gtk.Label(xalign=0)
    tier_lbl.get_style_context().add_class("label-muted")
    page.pack_start(tier_lbl, False, False, 0)

    features_lbl = Gtk.Label(xalign=0, wrap=True)
    features_lbl.get_style_context().add_class("label-muted")
    page.pack_start(features_lbl, False, False, 0)

    form = Gtk.Grid(column_spacing=10, row_spacing=8)
    email_entry = Gtk.Entry()
    email_entry.set_placeholder_text("Email for Stripe checkout (optional)")
    token_entry = Gtk.Entry()
    token_entry.set_placeholder_text("License token (cf_… from checkout success URL)")
    form.attach(Gtk.Label(label="Email", xalign=0), 0, 0, 1, 1)
    form.attach(email_entry, 1, 0, 1, 1)
    form.attach(Gtk.Label(label="License token", xalign=0), 0, 1, 1, 1)
    form.attach(token_entry, 1, 1, 1, 1)
    page.pack_start(form, False, False, 0)

    action_row = Gtk.Box(spacing=8)
    refresh_btn = Gtk.Button(label="Refresh status")
    subscribe_btn = Gtk.Button(label="Subscribe — this app")
    subscribe_btn.get_style_context().add_class("primary")
    bundle_btn = Gtk.Button(label="Subscribe — All Builders")
    activate_btn = Gtk.Button(label="Activate token")
    manage_btn = Gtk.Button(label="Manage billing")
    copy_btn = Gtk.Button(label="Copy token")
    action_row.pack_start(refresh_btn, False, False, 0)
    action_row.pack_start(subscribe_btn, False, False, 0)
    action_row.pack_start(bundle_btn, False, False, 0)
    action_row.pack_start(activate_btn, False, False, 0)
    action_row.pack_start(manage_btn, False, False, 0)
    action_row.pack_start(copy_btn, False, False, 0)
    page.pack_start(action_row, False, False, 0)

    hint = Gtk.Label(
        xalign=0,
        wrap=True,
        label=(
            "After checkout, paste the license token from the success page (or URL) and click "
            "Activate token. Manage billing opens Stripe to update payment or cancel."
        ),
    )
    hint.get_style_context().add_class("label-muted")
    page.pack_start(hint, False, False, 0)

    def set_busy(busy: bool) -> None:
        for w in (refresh_btn, subscribe_btn, bundle_btn, activate_btn, manage_btn, copy_btn):
            w.set_sensitive(not busy)

    def checkout(product: str | None = None) -> None:
        set_busy(True)

        def worker() -> None:
            try:
                req = CheckoutRequest(
                    email=email_entry.get_text().strip() or None,
                    product=product,
                )
                data = asyncio.run(create_checkout(req))
                url = str(data.get("checkout_url") or "")
                token = str(data.get("license_token") or "")
                if token:
                    GLib.idle_add(token_entry.set_text, token)
                if url and on_open_url:
                    GLib.idle_add(on_open_url, url)
                msg = "Checkout opened — complete payment, then activate your token."
                if on_status:
                    GLib.idle_add(on_status, msg)
            except Exception as exc:  # noqa: BLE001
                if on_status:
                    GLib.idle_add(on_status, f"Checkout failed: {exc}")
            finally:
                GLib.idle_add(set_busy, False)

        threading.Thread(target=worker, daemon=True).start()

    def subscribe(_w: Gtk.Widget | None = None) -> None:
        checkout(None)

    def subscribe_bundle(_w: Gtk.Widget | None = None) -> None:
        checkout(BUNDLE_SLUG)

    def apply_payload(payload: object) -> None:
        from studio.licensing.models import SubscriptionStatusResponse

        if not isinstance(payload, SubscriptionStatusResponse):
            status_lbl.set_text("Could not load subscription status.")
            return
        ent = payload.entitlement
        active = "Active" if ent.allows_premium() else "Inactive"
        status_lbl.set_text(f"{active} — {ent.message or ent.tier.value}")
        tier_lbl.set_text(
            f"Plan: {ent.plan or 'none'} · Tier: {ent.tier.value}"
            + (f" · Renews/ends: {ent.expires_at}" if ent.expires_at else "")
            + (f" · Trial ends: {ent.trial_ends_at}" if ent.trial_ends_at else "")
        )
        if payload.premium_features:
            features_lbl.set_text("Premium: " + ", ".join(payload.premium_features))
        tok = stored_license_token(product_slug)
        if tok and not token_entry.get_text().strip():
            token_entry.set_text(tok)

    def refresh(_w: Gtk.Widget | None = None) -> None:
        set_busy(True)

        def worker() -> None:
            try:
                payload = asyncio.run(subscription_payload())
                GLib.idle_add(apply_payload, payload)
                if on_status:
                    GLib.idle_add(on_status, "Subscription status updated.")
            except Exception as exc:  # noqa: BLE001
                GLib.idle_add(status_lbl.set_text, f"Status error: {exc}")
            finally:
                GLib.idle_add(set_busy, False)

        threading.Thread(target=worker, daemon=True).start()

    def activate(_w: Gtk.Widget | None = None) -> None:
        token = token_entry.get_text().strip()
        if not token:
            if on_status:
                on_status("Paste your license token first.")
            return
        set_busy(True)

        def worker() -> None:
            try:
                asyncio.run(activate_license(ActivateRequest(license_token=token)))
                if on_status:
                    GLib.idle_add(on_status, "License activated.")
                if on_changed:
                    GLib.idle_add(on_changed)
                GLib.idle_add(refresh, None)
            except Exception as exc:  # noqa: BLE001
                if on_status:
                    GLib.idle_add(on_status, f"Activation failed: {exc}")
            finally:
                GLib.idle_add(set_busy, False)

        threading.Thread(target=worker, daemon=True).start()

    def manage(_w: Gtk.Widget | None = None) -> None:
        token = token_entry.get_text().strip() or (stored_license_token(product_slug) or "")
        if not token:
            if on_open_url:
                on_open_url(BILLING_PORTAL_URL)
            elif on_status:
                on_status("Add a license token or open the billing help page.")
            return
        set_busy(True)

        def worker() -> None:
            try:
                url = asyncio.run(billing_portal_url(token))
                if on_open_url:
                    GLib.idle_add(on_open_url, url)
                elif on_status:
                    GLib.idle_add(on_status, url)
            except Exception as exc:  # noqa: BLE001
                if on_open_url:
                    GLib.idle_add(on_open_url, BILLING_PORTAL_URL)
                if on_status:
                    GLib.idle_add(on_status, f"{exc} — opened billing help page.")
            finally:
                GLib.idle_add(set_busy, False)

        threading.Thread(target=worker, daemon=True).start()

    def copy_token(_w: Gtk.Widget | None = None) -> None:
        tok = token_entry.get_text().strip() or (stored_license_token(product_slug) or "")
        if not tok:
            if on_status:
                on_status("No license token to copy.")
            return
        copy_to_clipboard(tok)
        if on_status:
            on_status("License token copied.")

    refresh_btn.connect("clicked", refresh)
    subscribe_btn.connect("clicked", subscribe)
    bundle_btn.connect("clicked", subscribe_bundle)
    activate_btn.connect("clicked", activate)
    manage_btn.connect("clicked", manage)
    copy_btn.connect("clicked", copy_token)

    GLib.idle_add(refresh, None)
    return page


def build_legal_page(
    *,
    product_name: str,
    on_open_url: Callable[[str], None] | None = None,
    on_manage_billing: Callable[[], None] | None = None,
) -> Gtk.Widget:
    info = legal_manifest()
    page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    page.set_margin_top(20)
    page.set_margin_bottom(20)
    page.set_margin_start(24)
    page.set_margin_end(24)

    title = Gtk.Label(xalign=0)
    title.set_markup("<span size='xx-large' weight='bold'>Legal &amp; compliance</span>")
    sub = Gtk.Label(
        label=info["trademark_disclaimer"],
        xalign=0,
        wrap=True,
    )
    sub.get_style_context().add_class("label-muted")
    page.pack_start(title, False, False, 0)
    page.pack_start(sub, False, False, 0)

    links = [
        ("Privacy policy", info["privacy_url"]),
        ("Terms of service", info["terms_url"]),
        ("Trademark notice", info["trademarks_url"]),
        ("Apple SDK on Linux", info["apple_sdk_url"]),
        ("Export and store distribution", info["export_url"]),
        ("Manage / cancel subscription", info["billing_portal_url"]),
        ("Support", info["support_url"]),
    ]
    for label, url in links:
        row = Gtk.Box(spacing=8)
        lbl = Gtk.Label(label=label, xalign=0)
        lbl.set_markup(f"<b>{label}</b>")
        btn = Gtk.Button(label="Open")
        if label == "Manage / cancel subscription" and on_manage_billing:
            btn.connect("clicked", lambda _w: on_manage_billing())
        else:
            btn.connect("clicked", lambda _w, u=url: on_open_url and on_open_url(u))
        row.pack_start(lbl, True, True, 0)
        row.pack_start(btn, False, False, 0)
        page.pack_start(row, False, False, 0)

    emails = Gtk.Label(
        xalign=0,
        wrap=True,
        label=(
            f"Support: {info['support_email']}  ·  Privacy: {info['privacy_email']}\n"
            f"Bundled licence: {info['license_path'] or 'LICENSE'}  ·  "
            f"Third-party: {info['notices_path'] or 'NOTICES.txt'}"
        ),
    )
    emails.get_style_context().add_class("label-muted")
    page.pack_start(emails, False, False, 0)

    note = Gtk.Label(
        xalign=0,
        wrap=True,
        label=(
            f"{product_name} subscriptions cover IDE and build orchestration — not "
            "Microsoft, Apple, or Google SDK licences. Code signing, notarization, "
            "and app-store submission remain your responsibility."
        ),
    )
    page.pack_start(note, False, False, 0)
    return page
