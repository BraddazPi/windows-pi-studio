#!/usr/bin/env bash
# Build CrossForge Windows Builder's own patched Tmds.DBus.Protocol (0.92.0 / CVE-2026-39959 fix)
# into toolchain/local-feed so restores never pull the vulnerable 0.20.0 from nuget.org.
set -euo pipefail
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
VENDOR="$ROOT/vendor/Tmds.DBus"
FEED="$ROOT/toolchain/local-feed"
DOTNET_ROOT="${DOTNET_ROOT:-$ROOT/toolchain/dotnet}"
DOTNET="$DOTNET_ROOT/dotnet"
VER="0.92.0"
TAG="rel/${VER}"

if [[ ! -x "$DOTNET" ]]; then
  echo "[*] SDK missing — installing studio toolchain first..."
  bash "$ROOT/scripts/install-dotnet.sh"
fi

mkdir -p "$ROOT/toolchain/downloads" "$FEED"
TGZ="$ROOT/toolchain/downloads/Tmds.DBus-${VER}.tar.gz"
if [[ ! -f "$VENDOR/src/Tmds.DBus.Protocol/Tmds.DBus.Protocol.csproj" ]]; then
  echo "[*] Fetching patched Tmds.DBus ${VER} source..."
  curl -fsSL -o "$TGZ" "https://codeload.github.com/tmds/Tmds.DBus/tar.gz/refs/tags/${TAG}"
  rm -rf "$VENDOR"
  mkdir -p "$VENDOR"
  tar -xzf "$TGZ" -C "$VENDOR" --strip-components=1
fi

# Stamp that this build is owned/verified by CrossForge Windows Builder.
README_STAMP="$VENDOR/src/Tmds.DBus.Protocol/WPS_SECURE_BUILD.md"
cat > "$README_STAMP" <<EOF
CrossForge Windows Builder secure rebuild
================================
Upstream: https://github.com/tmds/Tmds.DBus @ ${TAG}
Advisory: GHSA-xrw6-gwf8-vvr9 / CVE-2026-39959
This nupkg is packed locally into toolchain/local-feed and preferred over nuget.org.
EOF

export DOTNET_ROOT DOTNET_CLI_HOME="${WPS_DOTNET_CLI_HOME:-$ROOT/toolchain/dotnet-home}"
export NUGET_PACKAGES="${WPS_NUGET_CACHE:-$ROOT/toolchain/nuget-cache}"
export DOTNET_CLI_TELEMETRY_OPTOUT=1
mkdir -p "$DOTNET_CLI_HOME" "$NUGET_PACKAGES"

echo "[*] Packing Tmds.DBus.Protocol ${VER} → $FEED"
env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy -u ALL_PROXY -u all_proxy \
  "$DOTNET" pack "$VENDOR/src/Tmds.DBus.Protocol/Tmds.DBus.Protocol.csproj" \
    -c Release \
    -p:Version="$VER" \
    -p:PackageVersion="$VER" \
    -p:PackageReleaseNotes="CrossForge Windows Builder secure rebuild of ${TAG} (CVE-2026-39959 fix)." \
    -o "$FEED"

ls -la "$FEED"/Tmds.DBus.Protocol.*.nupkg
echo "[*] Local secure D-Bus package ready."
echo "    NuGet.config lists toolchain/local-feed ahead of nuget.org."
