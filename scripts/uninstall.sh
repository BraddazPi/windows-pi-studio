#!/usr/bin/env bash
set -euo pipefail

APP_ID="windows-pi-studio"
PREFIX="${WPS_INSTALL_PREFIX:-${XDG_DATA_HOME:-$HOME/.local/share}/$APP_ID}"
BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/$APP_ID"

rm -f "$BIN_DIR/windows-pi-studio"
rm -f "$APP_DIR/windows-pi-studio.desktop"
rm -f "$ICON_DIR/windows-pi-studio.svg"
rm -rf "$PREFIX" "$STATE_DIR"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APP_DIR" >/dev/null 2>&1 || true
fi

echo "CrossForge Windows Builder uninstalled."
echo "Your generated apps in ~/Documents/PiWindowsStudio were kept."
echo "A pinned .NET SDK under ~/Projects/windows-pi-studio/toolchain/dotnet was not touched."
