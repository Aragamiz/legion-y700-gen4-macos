// SPDX-License-Identifier: BSD-2-Clause-Patent
// Native Windows WinForms + Microsoft Edge WebView2 zero-console shell for Y700 Gen 4 Wizard.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net.Http;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using Microsoft.Win32;

namespace EldenWizardWin;

internal static class Program
{
    [STAThread]
    private static void Main()
    {
        ApplicationConfiguration.Initialize();
        Application.Run(new WizardForm());
    }
}

internal sealed class WizardForm : Form
{
    private readonly WebView2 _webView = new() { Dock = DockStyle.Fill };
    private Process? _backend;
    private string? _readyUrl;
    private bool _switchedFromCom;
    private string _sessionToken = "";
    private bool _closingHandled;

    [DllImport("dwmapi.dll")]
    private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

    public WizardForm()
    {
        Text = "Y700 四代安装向导";
        ClientSize = new Size(1080, 740);
        MinimumSize = new Size(880, 600);
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = IsWindowsDarkMode() ? Color.FromArgb(30, 30, 30) : Color.FromArgb(245, 245, 247);

        Controls.Add(_webView);
        HandleCreated += (_, _) => ApplyTitlebarTheme();
        Shown += async (_, _) => await InitializeAsync();
        FormClosing += OnWizardFormClosing;
    }

    private async void OnWizardFormClosing(object? sender, FormClosingEventArgs e)
    {
        if (_closingHandled || !_switchedFromCom || string.IsNullOrEmpty(_readyUrl) || string.IsNullOrEmpty(_sessionToken))
        {
            StopBackend();
            return;
        }

        var choice = MessageBox.Show(
            this,
            "本次曾将高通 9008 从传统串口 COM 驱动切换为 WinUSB 驱动。\n\n" +
            "是否现在一键切回原 COM 9008 驱动，方便刷机匣 / QFIL 等工具继续使用？\n\n" +
            "• 点「是」：弹出 1 次管理员授权后自动还原并退出（平板已重启拔线也生效）\n" +
            "• 点「否」：保留 WinUSB 驱动，下次使用本向导免切换",
            "Y700 四代安装向导",
            MessageBoxButtons.YesNo,
            MessageBoxIcon.Question
        );

        _closingHandled = true;
        if (choice != DialogResult.Yes)
        {
            StopBackend();
            return;
        }

        e.Cancel = true;
        Enabled = false;
        Cursor = Cursors.WaitCursor;
        Text = "Y700 四代安装向导 — 正在切回原 COM 9008 驱动…";
        try
        {
            using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(120) };
            using var req = new HttpRequestMessage(HttpMethod.Post, _readyUrl.TrimEnd('/') + "/api/revert-win-driver");
            req.Headers.Add("X-Elden-Token", _sessionToken);
            req.Content = new StringContent("{}", Encoding.UTF8, "application/json");
            using var resp = await http.SendAsync(req);
            if (!resp.IsSuccessStatusCode)
            {
                var body = await resp.Content.ReadAsStringAsync();
                MessageBox.Show(
                    this,
                    $"切回原 COM 9008 驱动未完成（下次打开向导可在「工具与日志」里重试）：\n{body}",
                    "Y700 四代安装向导",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Warning
                );
            }
        }
        catch (Exception ex)
        {
            MessageBox.Show(
                this,
                $"切回原 COM 9008 驱动时出错：{ex.Message}",
                "Y700 四代安装向导",
                MessageBoxButtons.OK,
                MessageBoxIcon.Warning
            );
        }
        finally
        {
            StopBackend();
            Close();
        }
    }

    private static bool IsWindowsDarkMode()
    {
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(
                @"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize");
            var val = key?.GetValue("AppsUseLightTheme");
            return val is int i && i == 0;
        }
        catch
        {
            return false;
        }
    }

    private void ApplyTitlebarTheme()
    {
        int useDark = IsWindowsDarkMode() ? 1 : 0;
        _ = DwmSetWindowAttribute(Handle, 20 /* DWMWA_USE_IMMERSIVE_DARK_MODE */, ref useDark, sizeof(int));
    }

    private static string? LocateAppRoot()
    {
        var envRoot = Environment.GetEnvironmentVariable("ELDEN_REPO_ROOT");
        if (!string.IsNullOrWhiteSpace(envRoot) && File.Exists(Path.Combine(envRoot, "elden_gui.py")))
            return envRoot;

        var baseDir = AppContext.BaseDirectory;
        var bundled = Path.Combine(baseDir, "app");
        if (File.Exists(Path.Combine(bundled, "elden_gui.py")))
            return bundled;

        var cur = new DirectoryInfo(baseDir);
        for (int i = 0; i < 8 && cur != null; i++, cur = cur.Parent)
        {
            if (File.Exists(Path.Combine(cur.FullName, "elden_gui.py")))
                return cur.FullName;
        }
        return null;
    }

    private static (string exe, string prefixArgs) LocatePython()
    {
        var baseDir = AppContext.BaseDirectory;
        var embed = Path.Combine(baseDir, "python-embed", "python.exe");
        if (File.Exists(embed))
            return (embed, "");

        foreach (var cand in new[] { "py.exe", "python.exe" })
        {
            var hit = FindOnPath(cand);
            if (hit != null)
                return (hit, cand.Equals("py.exe", StringComparison.OrdinalIgnoreCase) ? "-3 " : "");
        }
        return ("python.exe", "");
    }

    private static string? FindOnPath(string fileName)
    {
        var pathEnv = Environment.GetEnvironmentVariable("PATH") ?? "";
        foreach (var dir in pathEnv.Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries))
        {
            try
            {
                var full = Path.Combine(dir.Trim(), fileName);
                if (File.Exists(full))
                    return full;
            }
            catch { }
        }
        return null;
    }

    private async Task InitializeAsync()
    {
        var appRoot = LocateAppRoot();
        if (appRoot == null)
        {
            MessageBox.Show(
                this,
                "找不到向导核心脚本 elden_gui.py。请确认已完整解压整个压缩包后再双击 EldenWizard.exe。",
                "Y700 四代安装向导",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error
            );
            Close();
            return;
        }

        try
        {
            var userDataDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "EldenWizard",
                "WebView2"
            );
            Directory.CreateDirectory(userDataDir);
            var env = await CoreWebView2Environment.CreateAsync(null, userDataDir);
            await _webView.EnsureCoreWebView2Async(env);
            _webView.CoreWebView2.Settings.AreDefaultContextMenusEnabled = false;
            _webView.CoreWebView2.Settings.IsStatusBarEnabled = false;
            _webView.CoreWebView2.WebMessageReceived += OnWebMessageReceived;
            _webView.NavigateToString(
                "<!doctype html><meta charset='utf-8'><meta name='color-scheme' content='light dark'>" +
                "<body style='margin:0;height:100vh;display:grid;place-items:center;font-family:\"Microsoft YaHei\",sans-serif;'>" +
                "<div>正在启动 Y700 四代安装向导…</div></body>"
            );
        }
        catch (Exception ex)
        {
            MessageBox.Show(
                this,
                $"未能初始化 Windows WebView2 运行时：{ex.Message}\n\n请安装 Microsoft Edge WebView2 运行时，或直接运行 Elden一键向导.bat。",
                "Y700 四代安装向导",
                MessageBoxButtons.OK,
                MessageBoxIcon.Warning
            );
            Close();
            return;
        }

        var url = await StartBackendAsync(appRoot);
        if (url != null)
        {
            _readyUrl = url;
            _webView.Source = new Uri(url);
        }
    }

    private async Task<string?> StartBackendAsync(string appRoot)
    {
        var (pyExe, pyPrefix) = LocatePython();
        var scriptPath = Path.Combine(appRoot, "elden_gui.py");
        var psi = new ProcessStartInfo
        {
            FileName = pyExe,
            Arguments = $"{pyPrefix}\"{scriptPath}\" --no-browser --port 0 --ready-line",
            WorkingDirectory = appRoot,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8,
        };
        psi.Environment["PYTHONUNBUFFERED"] = "1";
        psi.Environment["PYTHONUTF8"] = "1";

        var binDir = Path.Combine(AppContext.BaseDirectory, "bin");
        var curPath = Environment.GetEnvironmentVariable("PATH") ?? "";
        if (Directory.Exists(binDir))
            psi.Environment["PATH"] = binDir + Path.PathSeparator + curPath;

        try
        {
            _backend = Process.Start(psi);
        }
        catch (Exception ex)
        {
            MessageBox.Show(
                this,
                $"启动 Python 后台失败：{ex.Message}\n请下载完整免安装绿色压缩包，或安装 Python 3.11+。",
                "Y700 四代安装向导",
                MessageBoxButtons.OK,
                MessageBoxIcon.Error
            );
            Close();
            return null;
        }

        if (_backend == null)
            return null;

        return await Task.Run(() =>
        {
            while (true)
            {
                var line = _backend.StandardOutput.ReadLine();
                if (line == null)
                    break;
                var trimmed = line.Trim();
                if (trimmed.StartsWith("ELDEN_GUI_READY ", StringComparison.Ordinal))
                    return trimmed.Substring("ELDEN_GUI_READY ".Length).Trim();
            }
            var err = _backend.StandardError.ReadToEnd();
            BeginInvoke(() =>
            {
                MessageBox.Show(
                    this,
                    $"向导后台服务未能正常启动：\n{err}",
                    "Y700 四代安装向导",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error
                );
                Close();
            });
            return null;
        });
    }

    private void OnWebMessageReceived(object? sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        try
        {
            using var doc = JsonDocument.Parse(e.WebMessageAsJson);
            var root = doc.RootElement;
            var type = root.TryGetProperty("type", out var t) ? t.GetString() : null;
            if (type == "pickPath")
            {
                var reqId = root.TryGetProperty("reqId", out var r) ? r.GetString() ?? "" : "";
                var kind = root.TryGetProperty("kind", out var k) ? k.GetString() ?? "file" : "file";
                string chosen = "";
                bool cancelled = true;
                if (kind == "dir")
                {
                    using var dlg = new FolderBrowserDialog { Description = "请选择文件夹" };
                    if (dlg.ShowDialog(this) == DialogResult.OK)
                    {
                        chosen = dlg.SelectedPath;
                        cancelled = false;
                    }
                }
                else
                {
                    using var dlg = new OpenFileDialog { Title = "请选择文件" };
                    if (dlg.ShowDialog(this) == DialogResult.OK)
                    {
                        chosen = dlg.FileName;
                        cancelled = false;
                    }
                }
                var reply = JsonSerializer.Serialize(new
                {
                    reqId,
                    payload = new { path = chosen, cancelled },
                });
                _webView.CoreWebView2?.PostWebMessageAsJson(reply);
            }
            else if (type == "openFolder")
            {
                var path = root.TryGetProperty("path", out var p) ? p.GetString() ?? "" : "";
                if (!string.IsNullOrWhiteSpace(path) && (Directory.Exists(path) || File.Exists(path)))
                {
                    var target = Directory.Exists(path) ? path : Path.GetDirectoryName(path) ?? path;
                    Process.Start(new ProcessStartInfo("explorer.exe", $"\"{target}\"") { UseShellExecute = true });
                }
            }
            else if (type == "winDriverState")
            {
                _switchedFromCom = root.TryGetProperty("switchedFromCom", out var sw) && sw.ValueKind == JsonValueKind.True;
                if (root.TryGetProperty("token", out var tok) && tok.ValueKind == JsonValueKind.String)
                    _sessionToken = tok.GetString() ?? "";
            }
        }
        catch { }
    }

    private void StopBackend()
    {
        try
        {
            if (_backend != null && !_backend.HasExited)
                _backend.Kill(entireProcessTree: true);
        }
        catch { }
        _backend = null;
    }
}
