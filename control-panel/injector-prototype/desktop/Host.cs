using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Interop;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.Wpf;
using Forms = System.Windows.Forms;

internal sealed class HostWindow : Window
{
    private const string PanelOrigin = "https://personal-skills.invalid/panel";
    private static readonly HashSet<string> Operations = new HashSet<string> {
        "read", "pickProject", "refresh", "sessions", "session", "clearSession",
        "select", "policy", "mode", "level", "reset", "copy", "launch", "report"
    };
    private readonly WebView2 panel = new WebView2();
    private readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 4000000 };
    private readonly Stopwatch startup = Stopwatch.StartNew();
    private Process bridge;
    private bool inProgress;
    private bool closing;

    private sealed class DialogOwner : Forms.IWin32Window
    {
        public IntPtr Handle { get; private set; }
        public DialogOwner(IntPtr handle) { Handle = handle; }
    }

    private HostWindow(string[] args)
    {
        Title = "Personal Skills · 本地工作台";
        Width = 890;
        Height = 760;
        MinWidth = 370;
        MinHeight = 450;
        Content = panel;
        Loaded += async (sender, eventArgs) => {
            try { await Start(args); }
            catch (Exception error)
            {
                if (args.Length == 6) File.WriteAllText(args[5], error.ToString());
                else MessageBox.Show(this, error.Message, Title);
                Environment.ExitCode = 2;
                Close();
            }
        };
        Closed += (sender, eventArgs) => {
            closing = true;
            panel.Dispose();
            if (bridge != null)
            {
                try { bridge.StandardInput.Close(); }
                catch (IOException) { }
                if (!bridge.WaitForExit(600)) bridge.Kill();
                bridge.Dispose();
            }
        };
    }

    private static string Quote(string path)
    {
        return "\"" + path.TrimEnd('\\') + "\"";
    }

    private async Task Start(string[] args)
    {
        if (args.Length != 4 && args.Length != 6) throw new InvalidOperationException("启动参数不完整。");
        bridge = Process.Start(new ProcessStartInfo {
            FileName = args[0], Arguments = "-X utf8 -B " + Quote(args[1]) + " " + Quote(args[2]),
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardInput = true,
            RedirectStandardOutput = true, StandardOutputEncoding = Encoding.UTF8,
            WorkingDirectory = Path.GetDirectoryName(args[1])
        });
        var initial = await Exchange(new Dictionary<string, object> { {"op", "bootstrap"} });
        object payload;
        if (!initial.TryGetValue("html", out payload))
            throw new InvalidOperationException(Convert.ToString(initial["error"]));
        byte[] page = Encoding.UTF8.GetBytes((string)payload);
        var environment = await CoreWebView2Environment.CreateAsync(null, args[3]);
        await panel.EnsureCoreWebView2Async(environment);
        var web = panel.CoreWebView2;
        web.Settings.AreHostObjectsAllowed = false;
        web.Settings.AreDevToolsEnabled = false;
        web.Settings.AreDefaultContextMenusEnabled = false;
        web.Settings.AreDefaultScriptDialogsEnabled = false;
        web.Settings.IsWebMessageEnabled = true;
        web.NavigationStarting += (sender, e) => e.Cancel = e.Uri != PanelOrigin;
        web.FrameNavigationStarting += (sender, e) => e.Cancel = true;
        web.NewWindowRequested += (sender, e) => e.Handled = true;
        web.DownloadStarting += (sender, e) => e.Cancel = true;
        web.PermissionRequested += (sender, e) => e.State = CoreWebView2PermissionState.Deny;
        web.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
        web.WebResourceRequested += (sender, e) => {
            if (e.Request.Uri == PanelOrigin && e.Request.Method == "GET")
                e.Response = environment.CreateWebResourceResponse(new MemoryStream(page), 200, "OK",
                    "Content-Type: text/html; charset=utf-8\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff");
            else
                e.Response = environment.CreateWebResourceResponse(new MemoryStream(), 403, "Forbidden", "");
        };
        web.WebMessageReceived += OnMessage;
        web.Navigate(PanelOrigin);
        if (args.Length == 6) await Smoke(web, args[4], args[5]);
    }

    private async Task<Dictionary<string, object>> Exchange(Dictionary<string, object> request)
    {
        await bridge.StandardInput.WriteLineAsync(json.Serialize(request));
        await bridge.StandardInput.FlushAsync();
        var next = bridge.StandardOutput.ReadLineAsync();
        if (await Task.WhenAny(next, Task.Delay(TimeSpan.FromSeconds(80))) != next)
        {
            if (!bridge.HasExited) bridge.Kill();
            throw new InvalidOperationException("本地后端超时，请重开工作台。");
        }
        string line = await next;
        if (String.IsNullOrEmpty(line)) throw new InvalidOperationException("本地后端已关闭。");
        return json.Deserialize<Dictionary<string, object>>(line);
    }

    private async void OnMessage(object sender, CoreWebView2WebMessageReceivedEventArgs eventArgs)
    {
        var web = panel.CoreWebView2;
        if (closing || eventArgs.Source != PanelOrigin || web.Source != PanelOrigin) return;
        if (inProgress) return;
        string message = eventArgs.WebMessageAsJson;
        var response = new Dictionary<string, object>();
        inProgress = true;
        try
        {
            if (message.Length > 8192) throw new InvalidOperationException("面板消息过大。");
            var request = json.Deserialize<Dictionary<string, object>>(message);
            string operation = request["op"] as string;
            if (!Operations.Contains(operation)) throw new InvalidOperationException("未知面板操作。");
            if (operation == "pickProject")
            {
                using (var picker = new Forms.FolderBrowserDialog())
                {
                    picker.Description = "请选择 Personal Skills 使用的本地项目目录";
                    picker.ShowNewFolderButton = false;
                    if (picker.ShowDialog(new DialogOwner(new WindowInteropHelper(this).Handle)) == Forms.DialogResult.OK)
                        response = await Exchange(new Dictionary<string, object> {
                            {"op", "project"}, {"path", picker.SelectedPath}
                        });
                    else response["cancelled"] = true;
                }
            }
            else
            {
                response = await Exchange(request);
                object clipboard;
                if (response.TryGetValue("clipboard", out clipboard))
                {
                    response.Remove("clipboard");
                    try
                    {
                        Clipboard.SetText((string)clipboard);
                        response["copied"] = true;
                    }
                    catch (System.Runtime.InteropServices.ExternalException)
                    {
                        response["error"] = "剪贴板暂不可用，请再次复制。";
                    }
                }
            }
        }
        catch (Exception error)
        {
            response.Clear();
            response["error"] = error.Message;
        }
        finally
        {
            inProgress = false;
            if (!closing && web.Source == PanelOrigin) web.PostWebMessageAsJson(json.Serialize(response));
        }
    }

    private async Task Smoke(CoreWebView2 web, string image, string result)
    {
        for (int tries = 0; tries < 120; tries++)
        {
            await Task.Delay(200);
            string status = await web.ExecuteScriptAsync(
                "document.querySelector('#status')?.textContent ?? ''");
            string value = json.Deserialize<string>(status);
            if (!value.Contains("个技能入口")) continue;
            long ready = startup.ElapsedMilliseconds;
            const string shadow = "document.querySelector('[data-personal-skills-fixture-toolbar]').shadowRoot";
            const string choosePackaged = "[..." + shadow + ".querySelectorAll('.item label')]" +
                ".find(label=>label.textContent.includes('实际封装')).querySelector('input').click()";
            await web.ExecuteScriptAsync(choosePackaged);
            await WaitForPanel(web, shadow + ".querySelectorAll('.chip').length === 1");
            await web.ExecuteScriptAsync(shadow + ".querySelector('button[data-category=Research]').click()");
            await web.ExecuteScriptAsync(choosePackaged);
            await WaitForPanel(web, shadow + ".querySelectorAll('.chip').length === 2");
            await web.ExecuteScriptAsync(
                "(function(){const field=" + shadow + ".querySelector('input[type=search]');" +
                "field.value='find-skills';field.dispatchEvent(new Event('input'));})();");
            await WaitForPanel(web, shadow + ".querySelector('.list').textContent.includes('find-skills')");
            var reloadTime = Stopwatch.StartNew();
            await web.ExecuteScriptAsync("document.getElementById('reload').click()");
            await WaitForPanel(web, shadow + ".querySelectorAll('.chip').length === 2");
            await WaitForPanel(web, shadow + ".querySelector('input[type=search]').value === 'find-skills'");
            long reloadMs = reloadTime.ElapsedMilliseconds;
            string check = await web.ExecuteScriptAsync(
                "(function(){const bar=document.querySelector('[data-personal-skills-fixture-toolbar]');" +
                "return {tabs:bar.shadowRoot.querySelectorAll('nav button').length," +
                "picked:bar.shadowRoot.querySelectorAll('.chip').length," +
                "rows:bar.shadowRoot.querySelectorAll('.item').length,status:document.querySelector('#status').textContent};})();"
            );
            using (var bitmap = File.Create(image))
                await web.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, bitmap);
            web.Navigate("data:text/html,outside-the-owned-page");
            await Task.Delay(300);
            if (web.Source != PanelOrigin) throw new InvalidOperationException("拒绝未知页面导航的测试失败。");
            await web.ExecuteScriptAsync("window.chrome.webview.postMessage({op:'project',path:'arbitrary'});");
            await WaitForPanel(web, "document.querySelector('#status').textContent.includes('未知面板操作')");
            var metrics = json.Deserialize<Dictionary<string, object>>(check);
            metrics["readyMs"] = ready;
            metrics["reloadMs"] = reloadMs;
            metrics["unknownPageRejected"] = true;
            metrics["rendererPathRejected"] = true;
            File.WriteAllText(result, json.Serialize(metrics), Encoding.UTF8);
            Close();
            return;
        }
        throw new InvalidOperationException("本地宿主未在时限内完成渲染。");
    }

    private static async Task WaitForPanel(CoreWebView2 web, string condition)
    {
        for (int tries = 0; tries < 100; tries++)
        {
            if (await web.ExecuteScriptAsync(condition) == "true") return;
            await Task.Delay(100);
        }
        throw new InvalidOperationException("面板交互测试未在时限内通过。");
    }

    [STAThread]
    private static int Main(string[] args)
    {
        new Application().Run(new HostWindow(args));
        return Environment.ExitCode;
    }
}
