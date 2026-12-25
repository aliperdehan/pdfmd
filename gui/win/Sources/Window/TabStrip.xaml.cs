using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;

namespace ColophonWin;

/// <summary>One open file as the page describes it.</summary>
public sealed record OpenFile(string Path, bool Dirty, bool Conflict);

/// <summary>A tab as it is shown.</summary>
public sealed class FileTab(string path) : INotifyPropertyChanged
{
    public event PropertyChangedEventHandler? PropertyChanged;

    public string Path { get; } = path;
    public string Label { get; private set; } = path;
    public bool Dirty { get; private set; }
    public bool Conflict { get; private set; }
    public string Tip => Conflict ? Path + "\nChanged by another program" : Dirty ? Path + "\nNot saved" : Path;
    public string Spoken => Tip.Replace("\n", ", ");

    internal void Take(OpenFile file, string label)
    {
        if (Label == label && Dirty == file.Dirty && Conflict == file.Conflict) return;
        (Label, Dirty, Conflict) = (label, file.Dirty, file.Conflict);
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(null));
    }
}

/// <summary>
/// The tabs in the title bar. The page owns the list: a click, a cross or a drag only asks it (the events), and
/// <see cref="Show"/> puts on screen what it answers.
/// </summary>
public partial class TabStrip : UserControl
{
    private readonly ObservableCollection<FileTab> _tabs = new();
    private IReadOnlyList<OpenFile> _files = [];
    private string? _current;
    private bool _showing;
    private FileTab? _held;      // the tab under the pressed button
    private double _from;
    private bool _dragging;

    public event Action<string>? Chosen;
    public event Action<string>? CloseAsked;
    public event Action<string, int>? Moved;
    public event Action? NewAsked;

    public TabStrip()
    {
        InitializeComponent();
        List.ItemsSource = _tabs;
    }

    internal IReadOnlyList<FileTab> Tabs => _tabs;
    internal string? Current => (List.SelectedItem as FileTab)?.Path;

    /// <summary>Stands in for the mouse under <c>--smoke</c>.</summary>
    internal void AskForSmoke(string what, string path, int place = 0)
    {
        if (what == "choose") List.SelectedItem = _tabs.First(t => t.Path == path);
        else if (what == "close") CloseAsked?.Invoke(path);
        else Moved?.Invoke(path, place);
    }

    /// <summary>The files' own names, and the whole path where two open files have the same name.</summary>
    internal static IReadOnlyList<string> Labels(IReadOnlyList<string> paths)
    {
        static string Name(string path) => path[(path.LastIndexOf('/') + 1)..];
        var often = paths.GroupBy(Name, StringComparer.OrdinalIgnoreCase).Where(g => g.Count() > 1).Select(g => g.Key)
            .ToHashSet(StringComparer.OrdinalIgnoreCase);
        return paths.Select(p => often.Contains(Name(p)) ? p : Name(p)).ToList();
    }

    /// <summary>Where a dragged tab goes: behind every other tab whose middle lies left of the mouse.</summary>
    internal static int PlaceFor(double mouse, IEnumerable<double> middlesOfTheOthers) => middlesOfTheOthers.Count(m => m < mouse);

    public void Show(IReadOnlyList<OpenFile> files, string? current)
    {
        _files = files;
        _current = current;
        if (_dragging) return;      // the list is shown when the tab is let go
        _showing = true;
        try
        {
            var labels = Labels(files.Select(f => f.Path).ToList());
            for (var i = 0; i < files.Count; i++)
            {
                var at = i;
                while (at < _tabs.Count && _tabs[at].Path != files[i].Path) at++;
                if (at == _tabs.Count) _tabs.Insert(i, new FileTab(files[i].Path));
                else if (at != i) _tabs.Move(at, i);
                _tabs[i].Take(files[i], labels[i]);
            }
            while (_tabs.Count > files.Count) _tabs.RemoveAt(_tabs.Count - 1);
            var chosen = _tabs.FirstOrDefault(t => t.Path == current);
            if (!ReferenceEquals(List.SelectedItem, chosen)) List.SelectedItem = chosen;
            if (chosen is not null) Dispatcher.BeginInvoke(System.Windows.Threading.DispatcherPriority.Loaded, () => List.ScrollIntoView(chosen));
        }
        finally { _showing = false; }
    }

    /// <summary>Shows the page's last list again, after something that it may have refused.</summary>
    public void ShowAgain() => Show(_files, _current);

    private void List_SelectionChanged(object sender, SelectionChangedEventArgs e)
    {
        if (!_showing && Current is { } path && path != _current) Chosen?.Invoke(path);
    }

    private void List_PreviewMouseWheel(object sender, MouseWheelEventArgs e)
    {
        if (List.Template.FindName("Scroller", List) is not ScrollViewer scroller) return;
        scroller.ScrollToHorizontalOffset(scroller.HorizontalOffset - e.Delta / 2.0);
        e.Handled = true;
    }

    private void New_Click(object sender, RoutedEventArgs e) => NewAsked?.Invoke();

    private void Cross_Click(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.DataContext is FileTab tab) CloseAsked?.Invoke(tab.Path);
    }

    private void Tab_Down(object sender, MouseButtonEventArgs e)
    {
        if (e.ChangedButton != MouseButton.Middle || (sender as ListBoxItem)?.DataContext is not FileTab tab) return;
        e.Handled = true;
        CloseAsked?.Invoke(tab.Path);
    }

    private void Tab_LeftDown(object sender, MouseButtonEventArgs e)
    {
        for (var at = e.OriginalSource as DependencyObject; at is not null && at != sender; at = VisualTreeHelper.GetParent(at))
            if (at is ButtonBase) return;
        // The list's own way of choosing would follow the mouse from tab to tab while the button is down.
        e.Handled = true;
        _held = (FileTab)((ListBoxItem)sender).DataContext;
        _from = e.GetPosition(List).X;
        List.SelectedItem = _held;
        CaptureMouse();      // not the tab itself: it leaves the list for a moment whenever it changes its place
    }

    protected override void OnMouseMove(MouseEventArgs e)
    {
        base.OnMouseMove(e);
        if (_held is not { } tab || e.LeftButton != MouseButtonState.Pressed) return;
        var x = e.GetPosition(List).X;
        if (!_dragging && Math.Abs(x - _from) < SystemParameters.MinimumHorizontalDragDistance) return;
        _dragging = true;
        var others = _tabs.Where(t => t != tab).Select(t => List.ItemContainerGenerator.ContainerFromItem(t)).OfType<ListBoxItem>()
            .Select(c => c.TranslatePoint(new Point(c.ActualWidth / 2, 0), List).X);
        var place = PlaceFor(x, others);
        var now = _tabs.IndexOf(tab);
        if (now < 0 || place == now) return;
        _showing = true;
        try { _tabs.Move(now, place); List.SelectedItem = tab; }
        finally { _showing = false; }
    }

    protected override void OnMouseLeftButtonUp(MouseButtonEventArgs e)
    {
        base.OnMouseLeftButtonUp(e);
        if (_held is not { } tab) return;
        var dragged = _dragging;
        _held = null;
        _dragging = false;
        ReleaseMouseCapture();
        if (!dragged) return;
        var place = _tabs.IndexOf(tab);
        if (place >= 0 && !(place < _files.Count && _files[place].Path == tab.Path)) Moved?.Invoke(tab.Path, place);
        else ShowAgain();
    }

    protected override void OnLostMouseCapture(MouseEventArgs e)
    {
        base.OnLostMouseCapture(e);
        if (_held is null) return;      // let go in the usual way
        _held = null;
        _dragging = false;
        ShowAgain();
    }
}
