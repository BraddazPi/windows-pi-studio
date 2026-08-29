"""Linux host architecture helpers — x86_64 and ARM64."""

from __future__ import annotations

import platform


def normalize_host_arch(machine: str | None = None) -> str:
    """Return 'arm64', 'x86_64', or raw machine string."""
    raw = (machine or platform.machine()).lower()
    if raw in {"aarch64", "arm64"}:
        return "arm64"
    if raw in {"x86_64", "amd64", "x64"}:
        return "x86_64"
    return raw


def host_is_arm64() -> bool:
    return normalize_host_arch() == "arm64"


def host_is_x86_64() -> bool:
    return normalize_host_arch() == "x86_64"


def host_arch_label() -> str:
    arch = normalize_host_arch()
    return {
        "arm64": "ARM64 Linux",
        "x86_64": "x86_64 Linux",
    }.get(arch, platform.machine())


def debian_java_homes() -> list[str]:
    """Common OpenJDK paths on Debian/Ubuntu for current host arch."""
    arch = normalize_host_arch()
    suffix = "arm64" if arch == "arm64" else "amd64"
    return [
        "/usr/lib/jvm/default-java",
        f"/usr/lib/jvm/java-21-openjdk-{suffix}",
        f"/usr/lib/jvm/java-17-openjdk-{suffix}",
        f"/usr/lib/jvm/java-11-openjdk-{suffix}",
    ]
