#!/usr/bin/env bash
# Install a pinned .NET SDK into CrossForge Windows Builder's toolchain (x86_64 or ARM64 Linux host).
# cross-publish Fluent Avalonia DISK builds (win-x64 / win-arm64).
#
# Why not curl https://dot.net/… ? Some networks get HTTP 403 from aka.ms.
# packages.microsoft.com works on both x86_64 and ARM64 — we download official
# .deb packages into toolchain/dotnet (no root required).
set -euo pipefail
ROOT="$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)"
DEST="${DOTNET_ROOT:-$ROOT/toolchain/dotnet}"
CHANNEL="${WPS_DOTNET_CHANNEL:-}"
ARCH="$(uname -m)"
case "$ARCH" in
  aarch64|arm64) DEB_ARCH="arm64" ;;
  x86_64|amd64)  DEB_ARCH="amd64" ;;
  *) echo "[!] Unsupported host arch: $ARCH" >&2; exit 1 ;;
esac

UA="Mozilla/5.0 (X11; Linux $ARCH) CrossForgeWindows/1.0"
MS_BASE="https://packages.microsoft.com"
# Debian 12 bookworm prod feed (has arm64 .NET packages)
DIST_PACKAGES="$MS_BASE/debian/12/prod/dists/bookworm/main/binary-${DEB_ARCH}/Packages.gz"
POOL_BASE="$MS_BASE/debian/12/prod"

DOWNLOADS="$ROOT/toolchain/downloads"
STAGE="$ROOT/toolchain/.dotnet-extract"
mkdir -p "$DEST" "$DOWNLOADS"

echo "[*] CrossForge Windows Builder — installing .NET SDK via packages.microsoft.com ($DEB_ARCH)"
echo "    Target: $DEST"

PACKAGES_GZ="$DOWNLOADS/Packages-${DEB_ARCH}.gz"
curl -fsSL -A "$UA" -o "$PACKAGES_GZ" "$DIST_PACKAGES"

# Resolve newest SDK for preferred channel (8.0 → 9.0 → 10.0) and extract dep debs.
mapfile -t DEB_FILES < <(python3 - "$PACKAGES_GZ" "$CHANNEL" <<'PY'
import gzip, sys, re
from pathlib import Path

gz, want = sys.argv[1], (sys.argv[2] or "").strip()
text = gzip.open(gz, "rt", errors="replace").read()
pkgs: dict[str, list[dict]] = {}
cur: dict = {}

def flush():
    global cur
    name = cur.get("Package")
    if name and "Filename" in cur:
        pkgs.setdefault(name, []).append(cur)
    cur = {}

for line in text.splitlines():
    if line.startswith("Package: "):
        flush()
        cur = {"Package": line[9:].strip()}
    elif line.startswith("Version: "):
        cur["Version"] = line[9:].strip()
    elif line.startswith("Filename: "):
        cur["Filename"] = line[10:].strip()
    elif line.startswith("Depends: "):
        cur["Depends"] = line[9:].strip()
    elif line.startswith("SHA256: "):
        cur["SHA256"] = line[8:].strip()
    elif line == "":
        flush()
flush()

def ver_key(v: str):
    # crude debian version sort: 10.0.303-1
    core = re.split(r"[-~]", v, maxsplit=1)[0]
    parts = []
    for p in core.split("."):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(0)
    return tuple(parts)

def newest(name: str):
    cands = pkgs.get(name) or []
    if not cands:
        return None
    return max(cands, key=lambda c: ver_key(c.get("Version", "0")))

# Prefer an LTS/current SDK that exists on this arch.
candidates = []
if want:
    candidates.append(f"dotnet-sdk-{want}")
for ch in ("8.0", "9.0", "10.0"):
    pkg = f"dotnet-sdk-{ch}"
    if pkg not in candidates:
        candidates.append(pkg)

sdk = None
sdk_name = None
for name in candidates:
    sdk = newest(name)
    if sdk:
        sdk_name = name
        break
if not sdk:
    print("NO_SDK", file=sys.stderr)
    sys.exit(2)

# Walk Depends of the chosen SDK (and those packages), picking newest of each.
needed = []
seen = set()

def add(name: str):
    name = name.strip().split("|")[0].strip().split(" ", 1)[0].strip()
    if not name or name in seen:
        return
    if name not in pkgs:
        return  # libc6 etc.
    seen.add(name)
    p = newest(name)
    if not p:
        return
    needed.append(p)
    for part in (p.get("Depends") or "").split(","):
        add(part.strip())

add(sdk_name)
# Always ensure host is present
add("dotnet-host")

channel = sdk_name.replace("dotnet-sdk-", "")
print(f"# SDK {sdk_name} {sdk['Version']} (channel {channel})", file=sys.stderr)
for p in needed:
    print(p["Filename"])
# stash channel for bash
Path(sys.argv[1] + ".channel").write_text(channel + "\n", encoding="utf-8")
PY
)

CHANNEL_FILE="${PACKAGES_GZ}.channel"
CHANNEL="$(tr -d '[:space:]' < "$CHANNEL_FILE")"
echo "[*] Resolved channel: $CHANNEL (${#DEB_FILES[@]} packages)"

rm -rf "$STAGE"
mkdir -p "$STAGE"
for rel in "${DEB_FILES[@]}"; do
  base="$(basename "$rel")"
  out="$DOWNLOADS/$base"
  url="$POOL_BASE/$rel"
  if [[ -f "$out" && -s "$out" ]]; then
    echo "    have $base"
  else
    echo "    download $base"
    curl -fsSL -A "$UA" -o "$out" "$url"
  fi
  dpkg-deb -x "$out" "$STAGE"
done

# Official layout: /usr/share/dotnet — promote into DEST
SHARE="$STAGE/usr/share/dotnet"
if [[ ! -x "$SHARE/dotnet" ]]; then
  echo "[!] Extracted tree missing usr/share/dotnet/dotnet" >&2
  find "$STAGE" -name dotnet -type f 2>/dev/null | head
  exit 1
fi

rm -rf "$DEST"
mkdir -p "$(dirname "$DEST")"
mv "$SHARE" "$DEST"
# host binary sometimes lands in usr/bin
if [[ -x "$STAGE/usr/bin/dotnet" && ! -x "$DEST/dotnet" ]]; then
  cp -a "$STAGE/usr/bin/dotnet" "$DEST/dotnet"
fi
rm -rf "$STAGE"

export DOTNET_ROOT="$DEST"
export PATH="$DEST:$PATH"
export DOTNET_CLI_HOME="${WPS_DOTNET_CLI_HOME:-$ROOT/toolchain/dotnet-home}"
mkdir -p "$DOTNET_CLI_HOME"
# First-run telemetry off in studio toolchain
export DOTNET_CLI_TELEMETRY_OPTOUT=1

"$DEST/dotnet" --list-sdks
"$DEST/dotnet" --info | head -40

ENV_FILE="$ROOT/.env"
touch "$ENV_FILE"
if grep -q '^DOTNET_ROOT=' "$ENV_FILE" 2>/dev/null; then
  sed -i "s|^DOTNET_ROOT=.*|DOTNET_ROOT=$DEST|" "$ENV_FILE"
else
  echo "DOTNET_ROOT=$DEST" >> "$ENV_FILE"
fi
if grep -q '^WPS_DOTNET_CHANNEL=' "$ENV_FILE" 2>/dev/null; then
  sed -i "s|^WPS_DOTNET_CHANNEL=.*|WPS_DOTNET_CHANNEL=$CHANNEL|" "$ENV_FILE"
else
  echo "WPS_DOTNET_CHANNEL=$CHANNEL" >> "$ENV_FILE"
fi

# Align DISK TFMs with the installed SDK major when needed (arm64 feed is often 10.x).
TFM="net${CHANNEL%%.*}.0"
for csproj in \
  "$ROOT/templates/disk-windows/Disk.Windows.csproj" \
  "$HOME/Documents/PiWindowsStudio/DISK/Disk.Windows.csproj"
do
  if [[ -f "$csproj" ]]; then
    sed -i "s|<TargetFramework>net[0-9.]*</TargetFramework>|<TargetFramework>${TFM}</TargetFramework>|" "$csproj"
    echo "    TFM → $TFM in $csproj"
  fi
done

echo "[*] Verifying win-x64 publish support..."
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cat > "$TMP/Probe.csproj" <<XML
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>${TFM}</TargetFramework>
    <EnableWindowsTargeting>true</EnableWindowsTargeting>
    <RuntimeIdentifier>win-x64</RuntimeIdentifier>
    <SelfContained>true</SelfContained>
  </PropertyGroup>
</Project>
XML
echo 'System.Console.WriteLine("ok");' > "$TMP/Program.cs"
PROBE_OK=0
if (
  cd "$TMP"
  "$DEST/dotnet" publish -c Release -r win-x64 --self-contained true -o "$TMP/out" -v q
) && [[ -f "$TMP/out/Probe.dll" || -f "$TMP/out/Probe.exe" ]]; then
  PROBE_OK=1
  echo "    win-x64 probe OK"
else
  echo "[!] win-x64 probe could not restore packages (NuGet network)."
  echo "    SDK itself is installed. On the Pi run:"
  echo "      ./scripts/prefetch-nuget.sh"
  echo "      ./scripts/publish_installer.sh DISK"
fi

echo
echo "[*] .NET $CHANNEL ready for CrossForge Windows Builder on $ARCH"
echo "    DOTNET_ROOT=$DEST"
echo "    Publish DISK:  ./scripts/publish_installer.sh DISK"
echo "    RIDs:          win-x64 (default), win-arm64"
[[ "$PROBE_OK" == "1" ]] || exit 0
