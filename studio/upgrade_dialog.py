"""Adobe-style upgrade dialog — proactive paywall before premium actions."""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from studio.licensing.models import Entitlement, SubscriptionTier
from studio.licensing.plans import PLANS, feature_label, upgrade_message
from studio.product import PRODUCT_NAME


def show_upgrade_dialog(
    parent: Gtk.Window | None,
    *,
    feature: str,
    entitlement: Entitlement | None = None,
    on_subscribe: Callable[[], None] | None = None,
    on_open_account: Callable[[], None] | None = None,
    on_open_url: Callable[[str], None] | None = None,
) -> None:
    """Show modal explaining locked feature with Upgrade / View plans actions."""
    dlg = Gtk.Dialog(
        title="Upgrade to CrossForge Pro",
        transient_for=parent,
        modal=True,
        destroy_with_parent=True,
    )
    dlg.set_default_size(520, 420)
    content = dlg.get_content_area()
    content.set_border_width(20)
    content.set_spacing(12)

    title = Gtk.Label(xalign=0)
    title.set_markup(f"<span size='large' weight='bold'>{feature_label(feature)}</span>")
    content.pack_start(title, False, False, 0)

    body = Gtk.Label(xalign=0, wrap=True)
    body.set_text(upgrade_message(feature, product_name=PRODUCT_NAME))
    content.pack_start(body, False, False, 0)

    if entitlement:
        status = Gtk.Label(xalign=0)
        if entitlement.tier == SubscriptionTier.trial and entitlement.trial_ends_at:
            status.set_text(f"Trial status: {entitlement.message}")
        elif entitlement.tier == SubscriptionTier.expired:
            status.set_text("Your trial has ended. Subscribe to continue.")
        else:
            status.set_text(entitlement.message or "Subscription required.")
        status.get_style_context().add_class("label-muted")
        content.pack_start(status, False, False, 0)

    # Mini plan comparison (Adobe shows tiers upfront)
    frame = Gtk.Frame(label="Plans")
    grid = Gtk.Grid(column_spacing=12, row_spacing=6, margin=8)
    for col, plan in enumerate(PLANS[1:], start=0):  # skip free tier column header
        name_lbl = Gtk.Label(label=str(plan["name"]), xalign=0)
        name_lbl.set_markup(f"<b>{plan['name']}</b>")
        price_lbl = Gtk.Label(label=str(plan["price"]), xalign=0)
        grid.attach(name_lbl, col * 2, 0, 1, 1)
        grid.attach(price_lbl, col * 2, 1, 1, 1)
    frame.add(grid)
    content.pack_start(frame, False, False, 0)

    dlg.add_button("Not now", Gtk.ResponseType.CANCEL)
    upgrade_btn = dlg.add_button("Upgrade", Gtk.ResponseType.OK)
    upgrade_btn.get_style_context().add_class("primary")
    if on_open_account:
        dlg.add_button("Account", Gtk.ResponseType.APPLY)

    dlg.show_all()
    resp = dlg.run()
    dlg.destroy()

    if resp == Gtk.ResponseType.OK:
        if on_subscribe:
            on_subscribe()
        elif on_open_url:
            from studio.legal_info import BILLING_PORTAL_URL
            on_open_url(BILLING_PORTAL_URL)
    elif resp == Gtk.ResponseType.APPLY and on_open_account:
        on_open_account()
