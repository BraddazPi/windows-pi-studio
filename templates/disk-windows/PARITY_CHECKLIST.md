# D.I.S.K Windows Parity Checklist

Desktop reference: **1.0.16** (`~/disk`, `scripts/smoke_audit.py`, `gui.py`).
Windows shell: FluentAvalonia / Win11 NavigationView (`templates/disk-windows`).

Use this list while building. Check an item only when the Windows app matches desktop capability — not when the AXAML placeholder exists.

## Core runtime

- [x] Embedded runtime archive includes `src/`, `config/`, `models/`, `data/` (incl. `master_seed/`)
- [x] Portable AI models travel with the desktop runtime embed
- [x] `win_bridge.py` configures `DISK_DATA_ROOT` / `DISK_SUPPORT_DIR` (`%LOCALAPPDATA%\D.I.S.K`) and binds `config_loader`
- [x] Parity version file `WINDOWS_PARITY_VERSION` = desktop `VERSION` (1.0.16)
- [x] `DISK_WINDOWS=1` so `host_profile.py` never classifies Windows as Pi
- [x] Host scaling (DirectML-class / high RAM) via `src/host_profile.py`
- [ ] First-launch CPython 3.13.5 download + venv + `requirements-windows.txt` (code present; verify on a Windows box)
- [ ] Master seed merge on first launch (`src.data_snapshot merge`)

## Main tabs (15 — match `gui.py` / macOS sidebar)

| Tab | Windows Nav item | Bridge snapshot | Continuous scan | Subtabs |
|-----|------------------|-----------------|-----------------|---------|
| Pipeline | `pipeline` | mirrors, presets, activity | yes | — |
| Security | `security` | VPN, proxy pool, kill switch | — | — |
| Algorithm | `algorithm` | probe metrics, dominance | yes | — |
| Election | `election` | nations, evidence | yes | Overview / Reach / Platforms |
| Propaganda | `propaganda` | campaigns, amplifiers, cognitive | yes | Campaigns / Amplifiers / Breakdown / Cognitive |
| AI Feed | `ai_feed` | operations, scored posts | yes | — |
| NATO Theatre | `theatre` | campaigns, actors, dossiers | yes | Campaigns / Actors / Amplifiers / Report |
| Clusters | `clusters` | bot vs human | yes | — |
| Shadow Fleet | `shadowfleet` | vessels, western components | yes | Shadow Fleet / Western Components |
| Hybrid | `hybrid` | attack catalog | yes | — |
| Reports | `reports` | period exports, charts | — | — |
| Tension | `tension` | grievances | yes | — |
| Units | `units` | conscription intel | yes | — |
| Help | `help` | `app_help.py` | — | — |
| Settings | NavigationView Settings | API keys, accelerator | — | — |

Shell navigation for all 15 is in `MainWindow.axaml`. Mark each specialist live only after a Windows run returns real rows (not empty fallback).

## Pipeline & presets

- [x] Preset picker: fast, standard, deep, analysis
- [x] Run pipeline command → `win_bridge.run_pipeline`
- [ ] Skip-scrape / demo toggles in Settings
- [x] Background watch (`run_watch_cycle`, ≥15 min)
- [ ] Activity log + mirror table (rows from snapshot; dedicated Activity section)

## Security

- [ ] VPN settings display (`vpn.py`)
- [ ] Proxy pool table (`proxy_pool.py`)
- [ ] Kill switch status

## Algorithm / Election / Propaganda / AI / Theatre / Clusters / Fleet / Hybrid / Reports / Tension / Units

- [ ] Live specialist refresh via `run_specialist` for each section that desktop scans
- [ ] Chart gallery from `charts/` (PNG)
- [ ] Map markers (Windows has no MapKit — use marker list + optional WebView)
- [ ] Dossier sheet from `load_dossier`

## Windows 11 UX (current OS aesthetic)

- [x] Mica backdrop (`TransparencyLevelHint=Mica`)
- [x] Client area into title bar (caption buttons stay OS-native)
- [x] FluentAvalonia theme: **system light/dark** + **user accent colour**
- [x] `UseSystemFontOnWindows` (Segoe UI Variable on Win11)
- [x] Left NavigationView (Win11 Settings / Store pattern), not a Tk notebook
- [x] CommandBar with labeled AppBarButtons
- [x] InfoBar for notices
- [x] Card-style intel rows (8px corner radius)
- [x] Metric chips
- [x] Inspector pane
- [x] Per-monitor DPI v2 manifest
- [ ] Snap layouts / compact overlay (optional)
- [ ] Windows Hello / credential locker for API keys (optional hardening)

## Smoke audit alignment (`scripts/smoke_audit.py`)

- [x] YAML configs present in embedded runtime (when WPS_DISK_ROOT is `~/disk`)
- [ ] Demo feature runners via `run_specialist` on Windows
- [x] Portable inference path + JSON fallbacks if Python missing

## Build & publish

- [x] CrossForge Windows Builder kit (`~/Projects/windows-pi-studio`)
- [x] Live project `~/Documents/PiWindowsStudio/DISK`
- [x] `scripts/publish_installer.sh` → `Desktop/Disk Installer/Windows/Current`
- [ ] Self-contained `DISK.exe` (`dotnet publish -r win-x64`) — needs `./scripts/install-dotnet.sh`
- [ ] Smoke on a real Windows 11 PC (Mica, accent, NavigationView, first-launch CPython)
