using System.ComponentModel;
using System.Windows;

namespace ColophonWin;

// Leaving a folder or closing the window: what is unsaved is saved or asked about first.
public partial class MainWindow
{
    // The page's ways to save. Each answers whether something is left, lines that wait for a choice included.
    private const string SaveEveryTab = "window.appSaveAll().then(function(r){return r.dirty})";
    private const string SaveWhatThePauseWould = "window.appSettle ? window.appSettle() : window.appDirty()";

    private async Task<bool> SavePageAsync(string call)
    {
        if (!_webReady) return true;
        // each call has an answer of its own: a late one must not answer the next
        var slot = "window.__left" + (++_saveCalls).ToString(System.Globalization.CultureInfo.InvariantCulture);
        var deadline = DateTime.UtcNow.AddSeconds(Math.Max(3, _settings.SaveTimeoutSeconds));
        await EvalAsync(slot + " = null; new Promise(function(done){done(" + call + ")})" +
            ".then(function(left){" + slot + " = !!left}, function(){" + slot + " = true}); 0", deadline - DateTime.UtcNow);
        while (DateTime.UtcNow < deadline)
        {
            var left = await EvalBoolAsync(slot, deadline - DateTime.UtcNow);
            if (left is not null) return left == false;
            await Task.Delay(50);
        }
        return false;
    }

    private async Task<bool> MayLeaveAsync(string what)
    {
        if (_leaving) return false;
        _leaving = true;
        try { return await AskToLeaveAsync(what) && MayEndBuild(what); }
        finally { _leaving = false; }
    }

    /// <summary>A build ends with its server, so leaving over one is asked about. Its old PDF stays as it is.</summary>
    private bool MayEndBuild(string what) =>
        !_building || _pageGone ||
        Ask("A build is still running.\n\nStop it before " + what + "?", MessageBoxButton.YesNo, MessageBoxImage.Question, MessageBoxResult.No) == MessageBoxResult.Yes;

    /// <summary>Whether the page has unsaved changes; null when it gave no answer within <c>PageAnswerSeconds</c>.</summary>
    private async Task<bool?> PageDirtyAsync()
    {
        var raw = await EvalAsync("window.appDirty ? window.appDirty() : null", TimeSpan.FromSeconds(Math.Max(1, _settings.PageAnswerSeconds)));
        return raw switch { null => null, "true" => true, "false" => false, _ => _dirty };      // "null": a page without appDirty, such as the welcome page
    }

    /// <summary>A page that hangs can neither save nor say what is unsaved, so only the person can let the window go.</summary>
    private bool LeaveSilentPage(string what) =>
        Ask("The page does not answer, so Colophon cannot tell whether everything is saved.\n\n" + what +
            " anyway? Changes that are not saved are lost.", MessageBoxButton.YesNo, MessageBoxImage.Warning, MessageBoxResult.No) == MessageBoxResult.Yes;

    /// <summary>Stands in for the person at the window's questions under <c>--smoke</c>.</summary>
    internal Func<string, MessageBoxResult>? AnswerForSmoke { get; set; }

    private MessageBoxResult Ask(string text, MessageBoxButton buttons, MessageBoxImage image, MessageBoxResult byDefault = MessageBoxResult.None) =>
        AnswerForSmoke is not null ? AnswerForSmoke(text) : MessageBox.Show(this, text, "Colophon", buttons, image, byDefault);

    private async Task<bool> AskToLeaveAsync(string what)
    {
        if (!_webReady || _pageGone) return true;
        var dirty = await PageDirtyAsync();
        if (_pageGone) return true;
        if (dirty is null) return LeaveSilentPage("Go on with " + what);
        if (dirty != true || await SavePageAsync(SaveWhatThePauseWould)) return true;

        var answer = Ask("This project has changes that are not saved.\n\nSave them before " + what + "?",
            MessageBoxButton.YesNoCancel, MessageBoxImage.Warning);
        if (answer == MessageBoxResult.Cancel) return false;
        if (answer == MessageBoxResult.No) return true;
        return await SavePageAsync(SaveEveryTab);
    }

    private async Task<bool> ConfirmCloseAsync()
    {
        if (!_webReady || _pageGone) return true;
        var dirty = await PageDirtyAsync();
        if (_pageGone) return true;
        if (dirty is null) return LeaveSilentPage("Close");
        if (dirty != true || await SavePageAsync(SaveWhatThePauseWould)) return true;

        var answer = Ask("This project has changes that are not saved.\n\nSave every tab with changes before closing?",
            MessageBoxButton.YesNoCancel, MessageBoxImage.Warning);
        if (answer == MessageBoxResult.Cancel) return false;
        if (answer == MessageBoxResult.No) return true;
        if (await SavePageAsync(SaveEveryTab)) return true;
        Ask("Some changes could not be saved, or lines wait for your choice. The window stays open; the page says which.",
            MessageBoxButton.OK, MessageBoxImage.Error);
        return false;
    }

    internal void CloseForSmoke()
    {
        _closingApproved = true;
        try { WindowPlacement.Save(this); } catch { }
        Close();
    }

    private async void Window_Closing(object? sender, CancelEventArgs e)
    {
        if (_closingApproved)
        {
            WindowPlacement.Save(this);
            FlushPageSettings();
            return;
        }
        e.Cancel = true;
        if (_leaving) return;
        _leaving = true;
        try
        {
            if (!await ConfirmCloseAsync() || !MayEndBuild("closing")) return;
            _closingApproved = true;
            WindowPlacement.Save(this);
        }
        finally { _leaving = false; }
        // Without a page to ask, nothing above waited and this is still inside the Closing event, where WPF refuses Close().
        await System.Windows.Threading.Dispatcher.Yield();
        Close();
    }

    protected override void OnClosed(EventArgs e)
    {
        _closed = true;
        FlushPageSettings();
        _theme.Dispose();
        StopServe();
        _job.Dispose();
        try { Web.Dispose(); } catch { }
        base.OnClosed(e);
    }
}
