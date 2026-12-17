using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;

[assembly: System.Reflection.AssemblyTitle("Codex Skill Bar")]
[assembly: System.Reflection.AssemblyProduct("Codex Skill Bar")]
[assembly: System.Reflection.AssemblyCompany("antipathy0")]

internal static class Launcher
{
    private static readonly Regex LaunchStage = new Regex(
        "\"(?:phase|state|client)\"\\s*:\\s*\"(watcher-ready|watcher-package-ready|watcher-requested|watcher-stopped|recovery-handoff|recovery-skipped|recovery-accepted|worker-requested|worker-started|client-started|backend-ready|native-fallback|launch-in-progress|fallback|activated|started|mounted|blocked)\"");

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int MessageBox(IntPtr owner, string text, string title, uint style);

    [STAThread]
    private static int Main(string[] args)
    {
        // Keep a named handle for the installer, allowing multiple launcher commands.
        using (var marker = new System.Threading.Mutex(false, @"Local\CodexSkillBar.Installed"))
            return Run(args);
    }

    private static int Run(string[] args)
    {
        Record("launcher-started");
        try
        {
            string source = Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,
                @"..\control-panel\native-prototype"));
            bool status = args.Length == 1 && args[0].Equals("-MountStatus", StringComparison.OrdinalIgnoreCase);
            bool observe = args.Length == 2 && args[1].Equals("-ObserveOnly", StringComparison.OrdinalIgnoreCase);
            bool watch = (args.Length == 1 || observe) && args[0].Equals("-Watch", StringComparison.OrdinalIgnoreCase);
            bool stop = args.Length == 1 && args[0].Equals("-StopWatching", StringComparison.OrdinalIgnoreCase);
            bool login = args.Length == 1 && args[0] == "-WatchOnLogin";
            bool settings = args.Length == 1 && args[0] == "-Settings";
            string script = Path.Combine(source, settings ? "Settings.ps1" :
                watch || stop || login ? "Watch-CodexStartup.ps1" : "Launch.ps1");
            if (!File.Exists(script))
                throw new FileNotFoundException("Launcher script missing. Reinstall Codex Skill Bar or rebuild the source checkout.", script);

            foreach (string arg in args)
                if (!Regex.IsMatch(arg, @"\A[-a-zA-Z0-9]+\z"))
                    throw new ArgumentException("Invalid launcher option.");

            var start = new ProcessStartInfo
            {
                FileName = Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"),
                Arguments = "-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File \"" + script + "\"" +
                    (login ? " -OnLogin" : settings ? "" : watch ? (observe ? " -ObserveOnly" : "") : stop ? " -Stop" : status ? " -MountStatus"
                        : " -Background -Daily -Wait 120 " + String.Join(" ", args)),
                WorkingDirectory = source,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8,
                StandardErrorEncoding = Encoding.UTF8
            };
            // The opt-in login listener must not keep the installer mutex or EXE open.
            if (login)
            {
                start.WorkingDirectory = Environment.SystemDirectory;
                start.RedirectStandardOutput = start.RedirectStandardError = false;
                start.StandardOutputEncoding = start.StandardErrorEncoding = null;
                using (Process listener = Process.Start(start)) { return 0; }
            }
            using (Process process = Process.Start(start))
            {
                var errors = process.StandardError.ReadToEndAsync();
                string lastStatus = null;
                string line;
                while ((line = process.StandardOutput.ReadLine()) != null)
                {
                    if (!String.IsNullOrWhiteSpace(line))
                        lastStatus = line;
                    foreach (Match match in LaunchStage.Matches(line))
                        Record(match.Groups[1].Value);
                }

                process.WaitForExit();
                Record("exit-" + process.ExitCode);
                if (process.ExitCode == 0)
                    return 0;

                string message = errors.GetAwaiter().GetResult().Trim();
                if (String.IsNullOrEmpty(message))
                    message = lastStatus ?? ("Exit code " + process.ExitCode);
                if (!status) ShowError(message.Length > 2000 ? message.Substring(0, 2000) : message);
                return process.ExitCode;
            }
        }
        catch (Exception error)
        {
            Record("launcher-error-" + error.GetType().Name);
            ShowError(error.Message);
            return 1;
        }
    }

    private static void Record(string stage)
    {
        try
        {
            string directory = Path.Combine(Environment.GetFolderPath(
                Environment.SpecialFolder.LocalApplicationData), "CodexSkillBar");
            Directory.CreateDirectory(directory);
            string log = Path.Combine(directory, "launcher.log");
            if (stage == "launcher-started" && File.Exists(log) && new FileInfo(log).Length > 65536)
                File.WriteAllText(log, String.Empty);
            string line = DateTimeOffset.Now.ToString("o") + " " + Process.GetCurrentProcess().Id + " " + stage;
            File.AppendAllText(log, line + Environment.NewLine);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }

    private static void ShowError(string message)
    {
        MessageBox(IntPtr.Zero, message, "Codex Skill Bar — 启动失败", 0x10);
    }
}
