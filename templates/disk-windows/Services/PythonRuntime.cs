using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text.Json;

namespace Disk.Windows.Services;

public static class PythonRuntime
{
    public static string SupportDir => RuntimeBootstrap.SupportRoot;

    public static string? ResolvedPython()
    {
        var venv = Path.Combine(SupportDir, "venv", "Scripts", "python.exe");
        if (File.Exists(venv))
            return venv;
        var embedded = Path.Combine(SupportDir, "runtime", "python.exe");
        if (File.Exists(embedded))
            return embedded;
        return null;
    }

    /// <summary>
    /// First-launch download of CPython 3.13 (python-build-standalone), matching Mac.
    /// Safe no-op if offline — the UI falls back to native JSON snapshots.
    /// </summary>
    public static void EnsureCPython()
    {
        if (ResolvedPython() is not null)
            return;
        var jsonPath = Path.Combine(AppContext.BaseDirectory, "Resources", "runtime.json");
        if (!File.Exists(jsonPath))
            return;
        using var doc = JsonDocument.Parse(File.ReadAllText(jsonPath));
        var arch = RuntimeInformation.OSArchitecture == Architecture.Arm64 ? "arm64" : "x86_64";
        if (!doc.RootElement.GetProperty("downloads").TryGetProperty(arch, out var spec))
            return;
        var url = spec.GetProperty("url").GetString();
        var sha = spec.GetProperty("sha256").GetString();
        if (string.IsNullOrWhiteSpace(url) || string.IsNullOrWhiteSpace(sha))
            return;
        var tmp = Path.Combine(Path.GetTempPath(), "disk-cpython.tgz");
        using (var http = new HttpClient())
        {
            var bytes = http.GetByteArrayAsync(url).GetAwaiter().GetResult();
            var got = Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();
            if (!got.Equals(sha, StringComparison.OrdinalIgnoreCase))
                throw new InvalidDataException("CPython archive SHA-256 mismatch");
            File.WriteAllBytes(tmp, bytes);
        }
        var dest = Path.Combine(SupportDir, "runtime");
        Directory.CreateDirectory(dest);
        // Extraction of the tarball is left to first-run on Windows (tar.exe is present on Win10+).
        var tar = Environment.GetEnvironmentVariable("COMSPEC") is not null ? "tar" : "tar";
        System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo
        {
            FileName = tar,
            Arguments = $"-xzf \"{tmp}\" -C \"{dest}\" --strip-components=1",
            CreateNoWindow = true,
            UseShellExecute = false,
        })?.WaitForExit();
    }
}
