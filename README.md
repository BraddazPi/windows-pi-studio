# CrossForge Windows Builder

Build native **Windows 10/11** applications from **any Linux workstation** (x86_64 or arm64). CrossForge Windows Builder is a GTK desktop IDE with a Fluent-style designer, .NET + Avalonia cross-compilation to `win-x64` / `win-arm64`, and **AI-agnostic** assistant connectivity.

> **Trademark:** CrossForge is not affiliated with Microsoft Corporation. This product is not Visual Studio™.

See **`~/Projects/ARCHITECTURE_HOSTS.md`** for x86_64 vs ARM64 Linux host support.

## Features

- New projects from the `avalonia-blank` template
- Visual designer → generated AXAML
- **AI Connect** — works with Cursor, Claude, Copilot, Windsurf, Aider, Ollama, or any HTTP-capable assistant
- Optional built-in chat (OpenAI-compatible, Anthropic, Ollama, or Cursor when configured)
- Cross-publish with `dotnet publish -r win-x64` / `win-arm64` from Linux
- Self-healing toolchain repair and legal compliance adaptation APIs

## AI assistant (any provider)

1. Open **AI Connect** in the app and copy the assistant prompt, **or**
2. Configure built-in chat under **Settings → AI Assistant** (`WPS_AI_PROVIDER` in `.env`).

External mode (`WPS_AI_PROVIDER=external`) is recommended for Snap installs — no API keys stored in the snap.

The local HTTP API (`GET /api/assistant/connect`, port **8767**) exposes OpenAPI for automation.

## Install

```bash
cd ~/Projects/windows-pi-studio
./scripts/install.sh
```

- **Menu:** CrossForge Windows Builder
- **CLI:** `crossforge-windows` (legacy: `windows-pi-studio`)
- **Projects:** `~/Documents/CrossForge/Windows`

Or install all three builders from **Desktop → CrossForge Builder Installer**.

## Toolchain

CrossForge installs .NET SDK under `toolchain/dotnet` when you run the setup wizard or **Build → Install .NET SDK**. SDK bits are downloaded from Microsoft on **your machine** — not bundled in CrossForge installers.

```bash
./scripts/install-dotnet.sh
./scripts/setup.sh
crossforge-windows
```

## Legal & compliance

| Document | Location |
|----------|----------|
| Licence | `LICENSE` |
| Privacy | https://crossforge.studio/legal/privacy |
| Terms | https://crossforge.studio/legal/terms |
| Third-party notices | `NOTICES.txt` |
| In-app | **Legal** sidebar |

Support: support@crossforge.studio · Cancel subscription: https://billing.crossforge.studio

## Environment

| Variable | Default | Meaning |
|---|---|---|
| `WPS_AI_PROVIDER` | `openai` | `external`, `openai`, `anthropic`, `ollama`, `cursor` |
| `WPS_AI_API_KEY` | — | Built-in chat API key |
| `WPS_HOST` | `127.0.0.1` | Bind address |
| `WPS_PORT` | `8767` | HTTP port |
| `WPS_PROJECTS_DIR` | `~/Documents/CrossForge/Windows` | Workspace |
| `CROSSFORGE_LICENSE_API` | `https://license.crossforge.studio` | Subscription |
| `DOTNET_ROOT` | `./toolchain/dotnet` | Pinned SDK |

Legacy `CURSOR_API_KEY` still works when `WPS_AI_PROVIDER=cursor`.

## Honest limits

- WinUI 3 / Windows App SDK require a Windows build host
- FluentAvalonia is the cross-platform Win11-style UI stack for Linux builds
- Code signing (Authenticode) for release builds is **your responsibility** — see `legal/EXPORT_COMPLIANCE.md`

## Legacy naming

Previously *CrossForge Windows Builder* / *CrossForge Windows Builder*. Subscription SKU `crossforge-windows-studio` unchanged.
