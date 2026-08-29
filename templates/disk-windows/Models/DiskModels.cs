namespace Disk.Windows.Models;

public sealed class IntelRow
{
    public string Id { get; init; } = "";
    public string Title { get; init; } = "";
    public string Subtitle { get; init; } = "";
    public string Detail { get; init; } = "";
    public string Badge { get; init; } = "";
    public string Handle { get; init; } = "";
    public bool HasBadge => !string.IsNullOrWhiteSpace(Badge);
}

public sealed class SectionSnapshot
{
    public static SectionSnapshot Empty { get; } = new();
    public List<IntelRow> Rows { get; init; } = [];
    public Dictionary<string, string> Metrics { get; init; } = [];
    public string Summary { get; init; } = "";
}

public sealed class BridgeConfig
{
    public bool Ok { get; init; }
    public string Error { get; init; } = "";
    public string Parity { get; init; } = "1.0.16";
    public string Version { get; init; } = "1.0.16";
    public string BackendLabel { get; init; } = "native-fallback";
    public string MasterSeedVersion { get; init; } = "—";
    public string HostLabel { get; init; } = "Windows";
    public string HostTier { get; init; } = "standard";
}

public static class DiskSection
{
    public static string Title(string tag) => tag switch
    {
        "pipeline" => "Pipeline",
        "security" => "Security",
        "algorithm" => "Algorithm",
        "election" => "Election",
        "propaganda" => "Propaganda",
        "ai_feed" => "AI Feed",
        "theatre" => "Theatre",
        "clusters" => "Clusters",
        "shadowfleet" => "Shadow Fleet",
        "hybrid" => "Hybrid",
        "reports" => "Reports",
        "tension" => "Tension",
        "units" => "Units",
        "help" => "Help",
        "activity" => "Activity",
        "settings" => "Settings",
        _ => tag,
    };

    public static IReadOnlyList<string> Subtabs(string tag) => tag switch
    {
        "election" => ["Overview", "Reach", "Platforms"],
        "propaganda" => ["Campaigns", "Amplifiers", "Breakdown", "Cognitive"],
        "theatre" => ["Campaigns", "Actors", "Amplifiers", "Report"],
        "shadowfleet" => ["Shadow Fleet", "Western Components"],
        _ => [],
    };
}
