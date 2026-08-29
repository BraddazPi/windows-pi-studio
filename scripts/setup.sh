#!/usr/bin/env bash
set -euo pipefail
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

python3 -m venv --system-site-packages .venv

PIP=(env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy -u ALL_PROXY -u all_proxy
  .venv/bin/pip)

"${PIP[@]}" install --upgrade pip
"${PIP[@]}" install --index-url https://pypi.org/simple \
  --trusted-host pypi.org \
  --trusted-host files.pythonhosted.org \
  -r requirements.txt

mkdir -p "$HOME/Documents/CrossForge/Windows"
echo
echo "Setup complete."
echo "Launch: ./scripts/windows-pi-studio"
if [[ ! -x "$ROOT/toolchain/dotnet/dotnet" ]]; then
  echo
  echo "[*] .NET SDK not in toolchain yet — installing for cross-compile builds..."
  bash "$ROOT/scripts/install-dotnet.sh"
else
  echo ".NET SDK: $ROOT/toolchain/dotnet (ok)"
fi
# Own patched D-Bus package for any project that still needs FreeDesktop.
if [[ ! -f "$ROOT/toolchain/local-feed/Tmds.DBus.Protocol.0.92.0.nupkg" ]]; then
  echo "[*] Building studio-owned secure Tmds.DBus.Protocol 0.92.0..."
  bash "$ROOT/scripts/build-secure-dbus.sh" || echo "[!] build-secure-dbus deferred (needs nuget.org once for pack deps)"
fi
echo "Or install to the menu with: ./scripts/install.sh"
