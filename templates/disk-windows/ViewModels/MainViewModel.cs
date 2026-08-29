using System.Collections.ObjectModel;
using System.Text.Json;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using Disk.Windows.Models;
using Disk.Windows.Services;

namespace Disk.Windows.ViewModels;

public partial class MainViewModel : ObservableObject
{
    private readonly PythonBridge _bridge = new();
    private CancellationTokenSource? _watchCts;

    [ObservableProperty] private string _section = "pipeline";
    [ObservableProperty] private string _sectionTitle = "Pipeline";
    [ObservableProperty] private string _preset = "standard";
    [ObservableProperty] private string _statusLine = "Starting…";
    [ObservableProperty] private string _hostLabel = "Windows";
    [ObservableProperty] private string _backend = "starting";
    [ObservableProperty] private string _appVersion = "1.0.16";
    [ObservableProperty] private string _notice = "";
    [ObservableProperty] private string _noticeTitle = "D.I.S.K";
    [ObservableProperty] private bool _noticeVisible;
    [ObservableProperty] private bool _isBusy;
    [ObservableProperty] private bool _watching;
    [ObservableProperty] private bool _inspectorVisible = true;
    [ObservableProperty] private IntelRow? _selectedRow;
    [ObservableProperty] private SectionSnapshot _snapshot = SectionSnapshot.Empty;
    [ObservableProperty] private string _subtab = "";
    [ObservableProperty] private bool _clusterEnabled;
    [ObservableProperty] private string _clusterRole = "coordinator";
    [ObservableProperty] private string _clusterToken = "disk-cluster";
    [ObservableProperty] private string _clusterHost = "";
    [ObservableProperty] private string _clusterStatusText = "Cluster off";

    public ObservableCollection<string> Presets { get; } = ["fast", "standard", "deep", "analysis"];
    public ObservableCollection<string> Subtabs { get; } = [];
    public ObservableCollection<MetricChip> MetricChips { get; } = [];
    public ObservableCollection<string> ClusterRoles { get; } = ["coordinator", "worker"];

    public bool HasSelection => SelectedRow is not null;
    public bool HasSubtabs => Subtabs.Count > 0;
    public bool ShowClusterPanel => Section == "settings";
    partial void OnSectionChanged(string value) => OnPropertyChanged(nameof(ShowClusterPanel));

    public void Startup()
    {
        StatusLine = "Loading Windows runtime…";
        Task.Run(() =>
        {
            RuntimeBootstrap.EnsureReady();
            var cfg = _bridge.Configure();
            Avalonia.Threading.Dispatcher.UIThread.Post(() =>
            {
                AppVersion = string.IsNullOrWhiteSpace(cfg.Version) ? "1.0.16" : cfg.Version;
                HostLabel = cfg.HostLabel;
                Backend = cfg.BackendLabel;
                Preset = cfg.HostTier is "high" ? "deep" : Preset;
                StatusLine = cfg.Ok ? $"Ready · {cfg.HostLabel}" : cfg.Error;
                NoticeTitle = cfg.Ok ? "Runtime" : "Fallback";
                Notice = cfg.Ok
                    ? $"Fluent Win11 shell · parity {cfg.Parity} · seed {cfg.MasterSeedVersion}"
                    : cfg.Error;
                NoticeVisible = true;
                Refresh();
                RefreshCluster();
            });
        });
    }

    public void SelectSection(string tag)
    {
        Section = tag;
        SectionTitle = DiskSection.Title(tag);
        Subtabs.Clear();
        foreach (var s in DiskSection.Subtabs(tag))
            Subtabs.Add(s);
        Subtab = Subtabs.FirstOrDefault() ?? "";
        OnPropertyChanged(nameof(HasSubtabs));
        Refresh();
        if (tag == "settings")
            RefreshCluster();
    }

    [RelayCommand]
    private void Refresh()
    {
        Task.Run(() =>
        {
            var snap = _bridge.SectionSnapshot(Section, Subtab);
            Avalonia.Threading.Dispatcher.UIThread.Post(() =>
            {
                Snapshot = snap;
                MetricChips.Clear();
                foreach (var kv in snap.Metrics)
                    MetricChips.Add(new MetricChip(kv.Key, kv.Value));
            });
        });
    }

    [RelayCommand]
    private void RunPipeline()
    {
        IsBusy = true;
        StatusLine = $"Pipeline {Preset}…";
        Task.Run(() =>
        {
            var result = _bridge.RunPipeline(Preset, skipScrape: false, demo: false);
            Avalonia.Threading.Dispatcher.UIThread.Post(() =>
            {
                IsBusy = false;
                StatusLine = result.Ok ? "Pipeline finished" : result.Error ?? "Pipeline failed";
                Refresh();
            });
        });
    }

    [RelayCommand]
    private void Stop()
    {
        Watching = false;
        _watchCts?.Cancel();
        IsBusy = false;
        StatusLine = "Stopped";
    }

    [RelayCommand]
    private void OpenDossier()
    {
        if (SelectedRow is null || string.IsNullOrWhiteSpace(SelectedRow.Handle))
            return;
        Task.Run(() =>
        {
            var body = _bridge.LoadDossier(SelectedRow.Handle);
            Avalonia.Threading.Dispatcher.UIThread.Post(() =>
            {
                NoticeTitle = SelectedRow.Title;
                Notice = body;
                NoticeVisible = true;
            });
        });
    }

    [RelayCommand]
    private void SaveCluster()
    {
        Task.Run(() =>
        {
            var payload = _bridge.ClusterSave(ClusterEnabled, ClusterRole, ClusterToken, ClusterHost);
            Avalonia.Threading.Dispatcher.UIThread.Post(() => ApplyClusterPayload(payload));
        });
    }

    [RelayCommand]
    private void RefreshCluster()
    {
        Task.Run(() =>
        {
            var payload = _bridge.ClusterStatus();
            Avalonia.Threading.Dispatcher.UIThread.Post(() => ApplyClusterPayload(payload));
        });
    }

    private void ApplyClusterPayload(JsonElement st)
    {
        ClusterEnabled = st.GetPropertyOrFalse("enabled");
        var role = st.Str("role", ClusterRole);
        if (!string.IsNullOrWhiteSpace(role))
            ClusterRole = role;
        var token = st.Str("token", "");
        if (!string.IsNullOrWhiteSpace(token))
            ClusterToken = token;
        ClusterHost = st.Str("coordinator_host", ClusterHost);
        var err = st.Str("error", "");
        if (!string.IsNullOrWhiteSpace(err) && !st.GetPropertyOrFalse("ok") && !ClusterEnabled)
        {
            ClusterStatusText = err;
            return;
        }
        if (!ClusterEnabled)
        {
            ClusterStatusText = "Cluster off — this machine analyses alone.";
            return;
        }
        if (string.Equals(ClusterRole, "worker", StringComparison.OrdinalIgnoreCase))
        {
            var running = st.GetPropertyOrFalse("worker_running") ? "running" : "not joined yet";
            var host = string.IsNullOrWhiteSpace(ClusterHost) ? "UDP beacon" : ClusterHost;
            ClusterStatusText = $"Worker {running} · coordinator {host}";
            return;
        }
        ClusterStatusText = $"Coordinator {st.Str("listen", "—")} · {st.Str("workers", "0")} worker(s)";
    }

    [RelayCommand]
    private void SelectRow(IntelRow? row)
    {
        SelectedRow = row;
        InspectorVisible = row is not null;
        OnPropertyChanged(nameof(HasSelection));
    }

    partial void OnWatchingChanged(bool value)
    {
        if (value)
            StartWatch();
        else
            _watchCts?.Cancel();
    }

    private void StartWatch()
    {
        _watchCts?.Cancel();
        _watchCts = new CancellationTokenSource();
        var token = _watchCts.Token;
        Task.Run(async () =>
        {
            var cycle = 0;
            while (!token.IsCancellationRequested)
            {
                cycle++;
                _bridge.RunWatchCycle(cycle);
                Avalonia.Threading.Dispatcher.UIThread.Post(Refresh);
                try
                {
                    await Task.Delay(TimeSpan.FromMinutes(Math.Max(8, 15)), token);
                }
                catch (TaskCanceledException)
                {
                    break;
                }
            }
        }, token);
    }
}

public sealed record MetricChip(string Key, string Value);
