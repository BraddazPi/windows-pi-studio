"""CrossForge Windows Builder — setup wizard (delegates to toolchain health)."""

from __future__ import annotations

from studio.toolchain_health import (
    health_report,
    maybe_show_wizard,
    registry,
    repair_toolchain,
    run_all_pending,
    save_experiment_recipe,
    setup_status,
    wizard_steps,
)

__all__ = [
    "health_report",
    "maybe_show_wizard",
    "registry",
    "repair_toolchain",
    "run_all_pending",
    "save_experiment_recipe",
    "setup_status",
    "wizard_steps",
]
