using System.IO.Compression;
using System.Text.Json;

namespace Disk.Windows.Services;

public static class RuntimeBootstrap
{
    public const string ParityVersion = "1.0.16";

    public static string SupportRoot =>
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "D.I.S.K");

    public static string RuntimeRoot => Path.Combine(SupportRoot, "disk_runtime");

    public static FileInfo BridgeScript
    {
        get
        {
            var beside = new FileInfo(Path.Combine(AppContext.BaseDirectory, "Resources", "win_bridge.py"));
            if (beside.Exists)
                return beside;
            return new FileInfo(Path.Combine(RuntimeRoot, "win_bridge.py"));
        }
    }

    public static void EnsureReady()
    {
        Directory.CreateDirectory(SupportRoot);
        Directory.CreateDirectory(RuntimeRoot);
        var marker = Path.Combine(RuntimeRoot, ".bundle_ready");
        var assetParity = ReadParityFromAssets();
        var installed = File.Exists(Path.Combine(RuntimeRoot, "WINDOWS_PARITY_VERSION"))
            ? File.ReadAllText(Path.Combine(RuntimeRoot, "WINDOWS_PARITY_VERSION")).Trim()
            : "";
        if (File.Exists(marker) && installed == assetParity && Directory.Exists(Path.Combine(RuntimeRoot, "src")))
            return;

        var gz = Path.Combine(AppContext.BaseDirectory, "Resources", "desktop_runtime", "disk_runtime.tar.gz");
        if (!File.Exists(gz))
            return;
        var parent = Directory.GetParent(RuntimeRoot)!;
        if (Directory.Exists(RuntimeRoot))
            Directory.Delete(RuntimeRoot, recursive: true);
        ExtractTarGz(gz, parent.FullName);
        File.WriteAllText(Path.Combine(RuntimeRoot, "WINDOWS_PARITY_VERSION"), assetParity);
        File.WriteAllText(marker, assetParity);
    }

    private static string ReadParityFromAssets()
    {
        var p = Path.Combine(AppContext.BaseDirectory, "Resources", "desktop_runtime", "WINDOWS_PARITY_VERSION");
        return File.Exists(p) ? File.ReadAllText(p).Trim() : ParityVersion;
    }

    private static void ExtractTarGz(string gzPath, string destParent)
    {
        using var fs = File.OpenRead(gzPath);
        using var gzip = new GZipStream(fs, CompressionMode.Decompress);
        var tarPath = Path.Combine(Path.GetTempPath(), "disk_runtime.tar");
        using (var tar = File.Create(tarPath))
            gzip.CopyTo(tar);
        System.Formats.Tar.TarFile.ExtractToDirectory(tarPath, destParent, overwriteFiles: true);
        try { File.Delete(tarPath); } catch { /* ignore */ }
    }
}
