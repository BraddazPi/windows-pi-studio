using System.Diagnostics;
using System.Text.Json;
using Disk.Windows.Models;

namespace Disk.Windows.Services;

public sealed class PythonBridge
{
    public BridgeConfig Configure()
    {
        var payload = Invoke("configure", RuntimeBootstrap.RuntimeRoot);
        if (payload.GetPropertyOrFalse("ok"))
        {
            var host = payload.TryGetProperty("host", out var h) ? h : default;
            return new BridgeConfig
            {
                Ok = true,
                Parity = payload.Str("parity", RuntimeBootstrap.ParityVersion),
                Version = payload.Str("version", "1.0.16"),
                BackendLabel = payload.Str("inference_backend", "cpython-3.13"),
                MasterSeedVersion = payload.TryGetProperty("master_seed", out var seed)
                    ? seed.Str("app_version", "—")
                    : "—",
                HostLabel = host.ValueKind == JsonValueKind.Object ? host.Str("label", "Windows") : "Windows",
                HostTier = host.ValueKind == JsonValueKind.Object ? host.Str("tier", "standard") : "standard",
            };
        }
        return new BridgeConfig
        {
            Ok = false,
            Error = payload.Str("error", "Python bridge unavailable"),
            BackendLabel = "native-fallback",
        };
    }

    public (bool Ok, string? Error) RunPipeline(string preset, bool skipScrape, bool demo) =>
        Result(Invoke("run_pipeline", preset, skipScrape ? "true" : "false", demo ? "true" : "false"));

    public (bool Ok, string? Error) RunWatchCycle(int cycle) =>
        Result(Invoke("run_watch_cycle", cycle.ToString()));

    public SectionSnapshot SectionSnapshot(string section, string subtab)
    {
        var payload = string.IsNullOrWhiteSpace(subtab)
            ? Invoke("section_snapshot", section)
            : Invoke("section_snapshot", section, subtab);
        if (!payload.GetPropertyOrFalse("ok"))
            return Models.SectionSnapshot.Empty;
        var rows = new List<IntelRow>();
        if (payload.TryGetProperty("rows", out var arr) && arr.ValueKind == JsonValueKind.Array)
        {
            foreach (var r in arr.EnumerateArray())
            {
                rows.Add(new IntelRow
                {
                    Id = r.Str("id"),
                    Title = r.Str("title"),
                    Subtitle = r.Str("subtitle"),
                    Detail = r.Str("detail"),
                    Badge = r.Str("badge"),
                    Handle = r.Str("handle"),
                });
            }
        }
        var metrics = new Dictionary<string, string>();
        if (payload.TryGetProperty("metrics", out var m) && m.ValueKind == JsonValueKind.Object)
        {
            foreach (var p in m.EnumerateObject())
                metrics[p.Name] = p.Value.ToString();
        }
        return new SectionSnapshot
        {
            Rows = rows,
            Metrics = metrics,
            Summary = payload.Str("summary"),
        };
    }

    public string LoadDossier(string handle)
    {
        var payload = Invoke("load_dossier", handle);
        return payload.Str("body", payload.Str("error", "No dossier"));
    }

    public JsonElement ClusterStatus() => Invoke("cluster_status");

    public JsonElement ClusterSave(bool enabled, string role, string token, string host) =>
        Invoke("cluster_save", enabled ? "true" : "false", role, token, host);

    private static (bool Ok, string? Error) Result(JsonElement payload) =>
        payload.GetPropertyOrFalse("ok")
            ? (true, null)
            : (false, payload.Str("error", "failed"));

    private static JsonElement Invoke(string function, params string[] args)
    {
        var python = PythonRuntime.ResolvedPython();
        var bridge = RuntimeBootstrap.BridgeScript;
        if (python is null || !bridge.Exists)
            return JsonDocument.Parse("""{"ok":false,"error":"python or win_bridge.py missing"}""").RootElement.Clone();

        var psi = new ProcessStartInfo
        {
            FileName = python,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            UseShellExecute = false,
            CreateNoWindow = true,
        };
        psi.ArgumentList.Add(bridge.FullName);
        psi.ArgumentList.Add(function);
        foreach (var a in args)
            psi.ArgumentList.Add(a);
        psi.Environment["DISK_DATA_ROOT"] = RuntimeBootstrap.RuntimeRoot;
        psi.Environment["DISK_SUPPORT_DIR"] = PythonRuntime.SupportDir;
        psi.Environment["DISK_WINDOWS"] = "1";
        psi.Environment["PYTHONPATH"] = RuntimeBootstrap.RuntimeRoot;
        psi.Environment["MPLBACKEND"] = "Agg";

        try
        {
            using var proc = Process.Start(psi);
            if (proc is null)
                return JsonDocument.Parse("""{"ok":false,"error":"failed to start python"}""").RootElement.Clone();
            var stdout = proc.StandardOutput.ReadToEnd();
            var stderr = proc.StandardError.ReadToEnd();
            proc.WaitForExit(120_000);
            try
            {
                return JsonDocument.Parse(stdout).RootElement.Clone();
            }
            catch (JsonException)
            {
                var err = string.IsNullOrWhiteSpace(stderr) ? "invalid bridge JSON" : stderr;
                var escaped = JsonSerializer.Serialize(err);
                return JsonDocument.Parse($@"{{""ok"":false,""error"":{escaped}}}").RootElement.Clone();
            }
        }
        catch (Exception ex)
        {
            var escaped = JsonSerializer.Serialize(ex.Message);
            return JsonDocument.Parse($@"{{""ok"":false,""error"":{escaped}}}").RootElement.Clone();
        }
    }
}

internal static class JsonExt
{
    public static string Str(this JsonElement el, string name, string fallback = "")
    {
        if (el.ValueKind != JsonValueKind.Object)
            return fallback;
        if (!el.TryGetProperty(name, out var v))
            return fallback;
        return v.ValueKind == JsonValueKind.String ? v.GetString() ?? fallback : v.ToString();
    }

    public static bool GetPropertyOrFalse(this JsonElement el, string name) =>
        el.ValueKind == JsonValueKind.Object
        && el.TryGetProperty(name, out var v)
        && v.ValueKind == JsonValueKind.True;
}
