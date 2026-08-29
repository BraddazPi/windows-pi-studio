#!/usr/bin/env bash
# Install CrossForge Windows Builder as a user application (menu + CLI).
set -euo pipefail

SRC="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
APP_ID="windows-pi-studio"
PREFIX="${WPS_INSTALL_PREFIX:-${XDG_DATA_HOME:-$HOME/.local/share}/$APP_ID}"
BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
PROJECTS_DIR="${WPS_PROJECTS_DIR:-$HOME/Documents/CrossForge/Windows}"

echo "Installing CrossForge Windows Builder"
echo "  from: $SRC"
echo "  to:   $PREFIX"

mkdir -p "$PREFIX" "$BIN_DIR" "$APP_DIR" "$ICON_DIR" "$PROJECTS_DIR"

if ! command -v rsync >/dev/null 2>&1; then
  echo "rsync is required for install" >&2
  exit 1
fi

rsync -a --delete \
  --exclude '.git/' \
  --exclude '.venv/' \
  --exclude '__pycache__/' \
  --exclude 'user_projects/' \
  --exclude 'toolchain/dotnet/' \
  --exclude 'toolchain/downloads/' \
  --exclude '.env' \
  --exclude '*.pyc' \
  --exclude '.cursor/' \
  "$SRC/" "$PREFIX/"

if [[ ! -f "$PREFIX/.env" ]]; then
  if [[ -f "$SRC/.env" ]]; then
    cp "$SRC/.env" "$PREFIX/.env"
  elif [[ -f "$SRC/.env.example" ]]; then
    cp "$SRC/.env.example" "$PREFIX/.env"
  else
    printf 'CURSOR_API_KEY=\n' >"$PREFIX/.env"
  fi
fi

ensure_env_key() {
  local key="$1"
  local value="$2"
  if ! grep -q "^${key}=" "$PREFIX/.env" 2>/dev/null; then
    if [[ "$value" == *" "* ]]; then
      printf '%s="%s"\n' "$key" "$value" >>"$PREFIX/.env"
    else
      printf '%s=%s\n' "$key" "$value" >>"$PREFIX/.env"
    fi
  fi
}

ensure_env_key WPS_PROJECTS_DIR "$PROJECTS_DIR"
ensure_env_key WPS_HOST "127.0.0.1"
ensure_env_key WPS_PORT "8767"
if [[ -d "$SRC/toolchain/dotnet" ]]; then
  ensure_env_key DOTNET_ROOT "$SRC/toolchain/dotnet"
fi

chmod +x "$PREFIX/scripts/"*.sh "$PREFIX/scripts/windows-pi-studio"

# Prefer the project tree's venv; build it there if needed so DOTNET stays in Projects.
# Peer studios share the same requirements — reuse their venv when offline.
if [[ ! -x "$SRC/.venv/bin/python" ]] \
  || ! "$SRC/.venv/bin/python" -c "import fastapi, cursor_sdk; import gi; gi.require_version('Gtk','3.0'); from gi.repository import Gtk" 2>/dev/null; then
  peer_venv=""
  for peer in android-pi-studio apple-pi-studio; do
    cand="${XDG_DATA_HOME:-$HOME/.local/share}/$peer/.venv"
    if [[ -x "$cand/bin/python" ]] \
      && "$cand/bin/python" -c "import fastapi, cursor_sdk; import gi; gi.require_version('Gtk','3.0'); from gi.repository import Gtk" 2>/dev/null; then
      peer_venv="$cand"
      break
    fi
  done
  if [[ -n "$peer_venv" ]]; then
    echo "Copying working virtualenv from peer studio…"
    mkdir -p "$SRC/.venv"
    rsync -a --delete "$peer_venv/" "$SRC/.venv/"
  else
    echo "Creating virtualenv in project tree…"
    "$SRC/scripts/setup.sh"
  fi
fi
echo "Copying virtualenv into install…"
mkdir -p "$PREFIX/.venv"
rsync -a --delete "$SRC/.venv/" "$PREFIX/.venv/"

cat >"$BIN_DIR/crossforge-windows" <<EOF
#!/usr/bin/env bash
export WPS_ROOT="$PREFIX"
exec "$PREFIX/scripts/windows-pi-studio" "\$@"
EOF
chmod +x "$BIN_DIR/crossforge-windows"
ln -sfn "$BIN_DIR/crossforge-windows" "$BIN_DIR/windows-pi-studio"

install -m 0644 "$PREFIX/packaging/windows-pi-studio.svg" "$ICON_DIR/crossforge-windows.svg"
ln -sfn "$ICON_DIR/crossforge-windows.svg" "$ICON_DIR/windows-pi-studio.svg" 2>/dev/null || \
  cp "$PREFIX/packaging/windows-pi-studio.svg" "$ICON_DIR/windows-pi-studio.svg"

cat >"$APP_DIR/crossforge-windows-studio.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=CrossForge Windows Builder
GenericName=Windows App Builder
Comment=Build native Windows apps from Linux with Cursor AI
Exec=$BIN_DIR/crossforge-windows
Icon=crossforge-windows
Terminal=false
Categories=Development;IDE;
Keywords=Windows;CrossForge;Fluent;Avalonia;Linux;Cursor;AI;
StartupNotify=true
StartupWMClass=crossforge-windows-studio
EOF
rm -f "$APP_DIR/windows-pi-studio.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APP_DIR" >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" >/dev/null 2>&1 || true
fi

echo
echo "Installed successfully."
echo "  Menu:   CrossForge Windows Builder"
echo "  CLI:    crossforge-windows"
echo "  Legacy: windows-pi-studio"
echo "  App:    $PREFIX"
echo "  Apps:   $PROJECTS_DIR"
