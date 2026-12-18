using System;
using System.Diagnostics;
using System.IO;

internal static class Program
{
    [STAThread]
    private static int Main()
    {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string pythonw = Path.Combine(root, "py312", "pythonw.exe");
        string runtime = Path.Combine(root, "fixed_runtime");
        string script = Path.Combine(runtime, "fixed_launcher.py");
        string log = Path.Combine(runtime, "native_launcher_error.txt");

        try
        {
            if (!File.Exists(pythonw))
                throw new FileNotFoundException("Missing Python runtime", pythonw);
            if (!File.Exists(script))
                throw new FileNotFoundException("Missing fixed launcher", script);

            ProcessStartInfo start = new ProcessStartInfo();
            start.FileName = pythonw;
            start.Arguments = "\"" + script + "\"";
            start.WorkingDirectory = runtime;
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            Process.Start(start);
            return 0;
        }
        catch (Exception ex)
        {
            File.WriteAllText(log, ex.ToString());
            return 1;
        }
    }
}
