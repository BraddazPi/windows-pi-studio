# CrossForge Windows Builder — secure dependency policy

## Zero tolerance

- `Directory.Build.props` enables NuGet audit at **low** and treats **NU1901–NU1904 as errors**.
- Publish fails closed if any known advisory remains in the graph.

## D.I.S.K for Windows (no D-Bus)

DISK ships as a **Windows-only** Fluent shell:

| Avoid | Use instead |
|-------|-------------|
| `Avalonia.Desktop` → FreeDesktop → `Tmds.DBus.Protocol` | `Avalonia.Win32` + `UseWin32()` |

That removes CVE-2026-39959 / GHSA-xrw6-gwf8-vvr9 from the Windows product entirely.

## Studio-owned patched D-Bus (when Linux stack is required)

Source: `vendor/Tmds.DBus` @ upstream `rel/0.92.0` (patched).

```bash
./scripts/build-secure-dbus.sh
```

Output: `toolchain/local-feed/Tmds.DBus.Protocol.0.92.0.nupkg`  
`NuGet.config` maps `Tmds.DBus.*` to that feed before nuget.org.
