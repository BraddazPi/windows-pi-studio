using Avalonia.Controls;
using Avalonia.Interactivity;
using Disk.Windows.ViewModels;
using FluentAvalonia.UI.Controls;

namespace Disk.Windows.Views;

public partial class MainWindow : Window
{
    public MainWindow()
    {
        InitializeComponent();
        Opened += (_, _) =>
        {
            if (DataContext is MainViewModel vm)
                vm.Startup();
            if (Nav.MenuItems.Count > 1 && Nav.MenuItems[1] is NavigationViewItem first)
                Nav.SelectedItem = first;
        };
    }

    private void OnNavChanged(object? sender, NavigationViewSelectionChangedEventArgs e)
    {
        if (DataContext is not MainViewModel vm)
            return;
        if (e.IsSettingsSelected)
        {
            vm.SelectSection("settings");
            return;
        }
        if (e.SelectedItem is NavigationViewItem item && item.Tag is string tag)
            vm.SelectSection(tag);
    }
}
