#!/usr/bin/env bash
# Prefetch NuGet packages needed to cross-publish templates from Linux
# (x86_64 or ARM64 host) into toolchain/nuget-cache for faster/offline builds.
set -euo pipefail
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
DOTNET_ROOT="${DOTNET_ROOT:-$ROOT/toolchain/dotnet}"
DOTNET="$DOTNET_ROOT/dotnet"
CACHE="${WPS_NUGET_CACHE:-$ROOT/toolchain/nuget-cache}"
CLI_HOME="${WPS_DOTNET_CLI_HOME:-$ROOT/toolchain/dotnet-home}"
DISK_PROJ="${1:-$HOME/Documents/PiWindowsStudio/DISK/Disk.Windows.csproj}"
RID="${WPS_DEFAULT_RID:-win-x64}"

if [[ ! -x "$DOTNET" ]]; then
  echo "[*] No SDK yet — installing into CrossForge Windows Builder toolchain..."
  bash "$ROOT/scripts/install-dotnet.sh"
fi
[[ -x "$DOTNET" ]] || { echo "[!] dotnet missing at $DOTNET_ROOT" >&2; exit 1; }
[[ -f "$DISK_PROJ" ]] || { echo "[!] Project not found: $DISK_PROJ" >&2; exit 1; }

mkdir -p "$CACHE" "$CLI_HOME"
export DOTNET_ROOT DOTNET_CLI_HOME="$CLI_HOME" DOTNET_CLI_TELEMETRY_OPTOUT=1
export NUGET_PACKAGES="$CACHE"

# Prefer clearing Cursor/sandbox proxies when running on the real Pi network.
# Zero tolerance: NU1901–NU1904 fail the restore (Directory.Build.props).
env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy \
    -u ALL_PROXY -u all_proxy \
  "$DOTNET" restore "$DISK_PROJ" \
    --packages "$CACHE" \
    -r "$RID" \
    -p:EnableWindowsTargeting=true \
    -p:NuGetAudit=true \
    -p:NuGetAuditLevel=low \
    -p:NuGetAuditMode=all \
    -warnaserror:NU1901,NU1902,NU1903,NU1904

# Prove the Windows graph does not pull the vulnerable D-Bus stack.
ASSETS="$(dirname "$DISK_PROJ")/obj/project.assets.json"
if [[ -f "$ASSETS" ]] && grep -q 'Tmds\.DBus' "$ASSETS"; then
  echo "[!] Tmds.DBus still appears in the restore graph — refuse to continue." >&2
  echo "    DISK must use Avalonia.Win32 only (no Avalonia.Desktop)." >&2
  exit 1
fi

echo "[*] NuGet cache ready (audit clean, no Tmds.DBus): $CACHE"
echo "    Publish: ./scripts/publish_installer.sh DISK"
