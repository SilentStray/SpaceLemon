// The bar at the bottom of the window: how busy the computer is
using System; using System.Linq; using System.Runtime.InteropServices; using System.Threading.Tasks; using System.Windows; using System.Windows.Automation; using System.Windows.Controls; using System.Windows.Threading;
using static U;

/// Reads the numbers from Windows and from the NVIDIA driver. What can't be read is -1
static class Meter
{
    [StructLayout(LayoutKind.Sequential)] struct Mem { public uint size, load; public ulong total, free, a, b, c, d, e; }
    [StructLayout(LayoutKind.Sequential)] struct Busy { public uint gpu, memory; }
    [StructLayout(LayoutKind.Sequential)] struct Vram { public ulong total, free, used; }
    [DllImport("kernel32.dll")] static extern bool GlobalMemoryStatusEx(ref Mem m);
    [DllImport("kernel32.dll")] static extern bool GetSystemTimes(out long idle, out long kernel, out long user);
    [DllImport("nvml.dll")] static extern int nvmlInit_v2();
    [DllImport("nvml.dll")] static extern int nvmlDeviceGetCount_v2(out uint n);
    [DllImport("nvml.dll")] static extern int nvmlDeviceGetHandleByIndex_v2(uint i, out IntPtr card);
    [DllImport("nvml.dll")] static extern int nvmlDeviceGetUtilizationRates(IntPtr card, out Busy b);
    [DllImport("nvml.dll")] static extern int nvmlDeviceGetMemoryInfo(IntPtr card, out Vram v);

    public class Now { public double cpu = -1, gpu = -1, ram, ramAll, vram, vramAll; }
    static long idle0, all0; static IntPtr card; static bool looked;

    /// Not for two threads at once. The first reading has no CPU number: it is the difference between two
    public static Now Read()
    {
        var n = new Now(); const double GB = 1024.0 * 1024 * 1024;
        if (GetSystemTimes(out var idle, out var kernel, out var user)) { long all = kernel + user; if (all0 > 0 && all > all0) n.cpu = Math.Max(0, 100 - 100.0 * (idle - idle0) / (all - all0)); idle0 = idle; all0 = all; } // kernel time has the idle time in it
        var m = new Mem { size = (uint)Marshal.SizeOf(typeof(Mem)) }; if (GlobalMemoryStatusEx(ref m)) { n.ramAll = m.total / GB; n.ram = (m.total - m.free) / GB; }
        try
        {
            if (!looked) { looked = true; Find(); }
            if (card != IntPtr.Zero)
            {
                if (nvmlDeviceGetUtilizationRates(card, out var b) == 0) n.gpu = b.gpu;
                if (nvmlDeviceGetMemoryInfo(card, out var v) == 0) { n.vramAll = v.total / GB; n.vram = v.used / GB; }
            }
        }
        catch (Exception e) when (e is DllNotFoundException || e is EntryPointNotFoundException || e is BadImageFormatException) { card = IntPtr.Zero; } // no NVIDIA driver
        return n;
    }
    /// With more than one card: the one with the most memory
    static void Find()
    {
        if (nvmlInit_v2() != 0 || nvmlDeviceGetCount_v2(out var many) != 0) return; ulong most = 0;
        for (uint i = 0; i < many; i++) if (nvmlDeviceGetHandleByIndex_v2(i, out var c) == 0 && nvmlDeviceGetMemoryInfo(c, out var v) == 0 && v.total > most) { most = v.total; card = c; }
    }
}

class UsageBar : Border
{
    class Part { public TextBlock text; public Border fill; public FrameworkElement view; }
    const double Wide = 70; readonly DispatcherTimer timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(2) }; readonly Part cpu, ram, gpu, vram; bool busy;

    public UsageBar()
    {
        Background = Brush("panel"); BorderBrush = Brush("line"); BorderThickness = new Thickness(0, 1, 0, 0); Padding = new Thickness(14, 4, 14, 4);
        cpu = Make("CPU", 42, "How busy the processor is"); ram = Make("RAM", 98, "Memory of the computer in use, by all programs together"); gpu = Make("GPU", 42, "How busy the graphics card is. It is at work while pictures are being drawn");
        vram = Make("VRAM", 98, "Memory of the graphics card in use, by all programs together. The model stays in it between pictures, so it is normal that this is high");
        var row = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right }; foreach (var p in new[] { cpu, ram, gpu, vram }) row.Children.Add(p.view); Child = row;
        timer.Tick += (s, e) => Look(); Loaded += (s, e) => { Look(); timer.Start(); }; Unloaded += (s, e) => timer.Stop();
    }
    static Part Make(string name, double room, string tip)
    {
        var p = new Part { text = T("-", "text", 12), fill = new Border { Background = Brush("lemon"), CornerRadius = new CornerRadius(3), HorizontalAlignment = HorizontalAlignment.Left, Width = 0 } };
        p.text.Width = room; p.text.TextWrapping = TextWrapping.NoWrap; p.text.VerticalAlignment = VerticalAlignment.Center; AutomationProperties.SetName(p.text, name + " -");
        var label = T(name, "soft", 12); label.VerticalAlignment = VerticalAlignment.Center; var track = new Border { Width = Wide, Height = 6, CornerRadius = new CornerRadius(3), Background = Brush("line"), Child = p.fill, Margin = new Thickness(7, 0, 8, 0), VerticalAlignment = VerticalAlignment.Center };
        p.view = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(18, 0, 0, 0), Background = System.Windows.Media.Brushes.Transparent, ToolTip = tip, Children = { label, track, p.text } }; return p;
    }
    static void Set(Part p, string name, double share, string text)
    {
        p.text.Text = text; AutomationProperties.SetName(p.text, name + " " + text); p.fill.Width = Wide * Math.Min(1, Math.Max(0, share)); p.fill.Background = Brush(share >= .95 ? "bad" : "lemon");
    }
    async void Look()
    {
        if (busy || !IsVisible || Window.GetWindow(this)?.WindowState == WindowState.Minimized) return; busy = true;
        try
        {
            var n = await Task.Run(() => Meter.Read()); string of(double a, double b) => $"{a:0.0} / {b:0} GB";
            if (n.cpu >= 0) Set(cpu, "CPU", n.cpu / 100, $"{n.cpu:0}%"); if (n.ramAll > 0) Set(ram, "RAM", n.ram / n.ramAll, of(n.ram, n.ramAll));
            gpu.view.Visibility = n.gpu >= 0 ? Visibility.Visible : Visibility.Collapsed; if (n.gpu >= 0) Set(gpu, "GPU", n.gpu / 100, $"{n.gpu:0}%");
            vram.view.Visibility = n.vramAll > 0 ? Visibility.Visible : Visibility.Collapsed; if (n.vramAll > 0) Set(vram, "VRAM", n.vram / n.vramAll, of(n.vram, n.vramAll));
        }
        finally { busy = false; }
    }
}
