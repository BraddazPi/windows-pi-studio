using Avalonia;
using System;

namespace Disk.Windows;

internal static class Program
{
    [STAThread]
    public static void Main(string[] args) =>
        BuildAvaloniaApp().StartWithClassicDesktopLifetime(args);

    // Win32 only — do not UsePlatformDetect() (that pulls Linux FreeDesktop/D-Bus on some hosts).
    public static AppBuilder BuildAvaloniaApp() =>
        AppBuilder.Configure<App>()
            .UseWin32()
            .WithInterFont()
            .LogToTrace();
}
