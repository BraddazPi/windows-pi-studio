"""First-run setup wizard — one-click toolchain provisioning."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk


@dataclass(frozen=True)
class WizardStep:
    step_id: str
    title: str
    blurb: str
    is_done: Callable[[], bool]
    run: Callable[[], dict]


def _idle(fn: Callable[[], None]) -> None:
    GLib.idle_add(fn)


class SetupWizardDialog(Gtk.Dialog):
    """Modal wizard that runs pending setup steps sequentially."""

    def __init__(
        self,
        parent: Gtk.Window,
        *,
        product_name: str,
        steps: list[WizardStep],
    ) -> None:
        pending = [s for s in steps if not s.is_done()]
        super().__init__(
            title=f"Welcome to {product_name}",
            transient_for=parent,
            modal=True,
            destroy_with_parent=True,
        )
        self.set_default_size(640, 520)
        self.set_deletable(False)
        self._steps = steps
        self._pending = pending
        self._running = False
        self._row_labels: dict[str, Gtk.Label] = {}

        content = self.get_content_area()
        content.set_margin_top(20)
        content.set_margin_bottom(12)
        content.set_margin_start(24)
        content.set_margin_end(24)
        content.set_spacing(12)

        head = Gtk.Label(xalign=0)
        head.set_markup(
            f"<span size='large' weight='bold'>Let's get {product_name} ready</span>"
        )
        sub = Gtk.Label(
            xalign=0,
            wrap=True,
            label=(
                "CrossForge downloads official toolchains from Microsoft, Apple, and Google "
                "on your machine — once. Click the button below and approve any system prompts; "
                "we handle the rest."
            ),
        )
        sub.get_style_context().add_class("label-muted")
        content.pack_start(head, False, False, 0)
        content.pack_start(sub, False, False, 0)

        list_box = Gtk.ListBox()
        list_box.set_selection_mode(Gtk.SelectionMode.NONE)
        list_box.get_style_context().add_class("setup-steps")
        for step in steps:
            row = Gtk.ListBoxRow()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            box.set_margin_top(8)
            box.set_margin_bottom(8)
            title = Gtk.Label(xalign=0)
            mark = "✓" if step.is_done() else "○"
            title.set_markup(f"<b>{mark}  {step.title}</b>")
            detail = Gtk.Label(label=step.blurb, xalign=0, wrap=True)
            detail.get_style_context().add_class("label-muted")
            box.pack_start(title, False, False, 0)
            box.pack_start(detail, False, False, 0)
            row.add(box)
            list_box.add(row)
            self._row_labels[step.step_id] = title
        content.pack_start(list_box, False, False, 0)

        self._progress = Gtk.ProgressBar()
        self._progress.set_show_text(True)
        self._progress.set_text("Ready when you are")
        content.pack_start(self._progress, False, False, 0)

        self._log = Gtk.TextView()
        self._log.set_editable(False)
        self._log.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._log.set_size_request(-1, 120)
        scroll = Gtk.ScrolledWindow()
        scroll.add(self._log)
        content.pack_start(scroll, True, True, 0)

        self._primary = self.add_button("Set up automatically", Gtk.ResponseType.OK)
        self._primary.get_style_context().add_class("suggested-action")
        if not pending:
            self._primary.set_label("All set — continue")
            self._progress.set_fraction(1.0)
            self._progress.set_text("Everything is ready")
        self.add_button("Continue without setup", Gtk.ResponseType.CANCEL)
        self.show_all()

    def _append_log(self, text: str) -> None:
        buf = self._log.get_buffer()
        buf.insert(buf.get_end_iter(), text.rstrip() + "\n")

    def _refresh_marks(self) -> None:
        for step in self._steps:
            label = self._row_labels.get(step.step_id)
            if label:
                mark = "✓" if step.is_done() else "○"
                label.set_markup(f"<b>{mark}  {step.title}</b>")

    def run_automatically(self, on_finished: Callable[[bool], None] | None = None) -> None:
        if self._running:
            return
        todo = [s for s in self._steps if not s.is_done()]
        if not todo:
            if on_finished:
                on_finished(True)
            return

        self._running = True
        self._primary.set_sensitive(False)
        total = len(todo)

        def worker() -> None:
            ok_all = True
            for idx, step in enumerate(todo, start=1):

                def start_step(i=idx, t=total, s=step) -> None:
                    self._progress.set_fraction((i - 1) / t)
                    self._progress.set_text(f"Step {i} of {t}: {s.title}…")
                    self._append_log(f"→ {s.title}")

                _idle(start_step)

                try:
                    result = step.run()
                except Exception as exc:  # noqa: BLE001
                    result = {"status": "error", "output": str(exc)}

                status = str(result.get("status", "error"))
                output = str(result.get("output") or "")
                if output:
                    _idle(lambda t=output: self._append_log(t[-4000:]))

                if status != "ok" and not step.is_done():
                    ok_all = False
                    _idle(lambda s=step: self._append_log(f"✗ {s.title} needs attention."))
                    break

                _idle(self._refresh_marks)

            def finish() -> None:
                self._running = False
                self._primary.set_sensitive(True)
                if ok_all and all(s.is_done() for s in self._steps):
                    self._progress.set_fraction(1.0)
                    self._progress.set_text("All done — happy building!")
                    self._primary.set_label("Continue")
                    self._append_log("Setup complete.")
                else:
                    self._progress.set_text("Some steps need help — see log above")
                if on_finished:
                    on_finished(ok_all and all(s.is_done() for s in self._steps))

            _idle(finish)

        threading.Thread(target=worker, daemon=True).start()


def offer_setup_wizard(
    parent: Gtk.Window,
    *,
    product_name: str,
    steps: list[WizardStep],
    on_complete: Callable[[], None] | None = None,
) -> None:
    """Show wizard when anything is still pending."""
    if all(s.is_done() for s in steps):
        return
    dialog = SetupWizardDialog(parent, product_name=product_name, steps=steps)

    def on_response(_dlg: Gtk.Dialog, response: Gtk.ResponseId) -> None:
        if response == Gtk.ResponseType.CANCEL:
            dialog.destroy()
            return
        if response == Gtk.ResponseType.OK:
            if all(s.is_done() for s in steps):
                dialog.destroy()
                if on_complete:
                    on_complete()
                return

            def finished(ok: bool) -> None:
                if ok:
                    dialog.destroy()
                    if on_complete:
                        on_complete()

            dialog.run_automatically(on_finished=finished)

    dialog.connect("response", on_response)
    dialog.present()
