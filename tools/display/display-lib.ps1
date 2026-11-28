# Shared Win32 display helpers for the KARDS display guard.
# Dot-source this file, then call Get-PrimaryDisplay / Set-PrimaryResolution.

if (-not ('DispTools' -as [type])) {
  Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

public static class DispTools {
  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
  public struct DEVMODEW {
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmDeviceName;
    public ushort dmSpecVersion; public ushort dmDriverVersion; public ushort dmSize; public ushort dmDriverExtra;
    public uint dmFields; public int dmPositionX; public int dmPositionY; public uint dmDisplayOrientation; public uint dmDisplayFixedOutput;
    public short dmColor; public short dmDuplex; public short dmYResolution; public short dmTTOption; public short dmCollate;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmFormName;
    public ushort dmLogPixels; public uint dmBitsPerPel; public uint dmPelsWidth; public uint dmPelsHeight;
    public uint dmDisplayFlags; public uint dmDisplayFrequency;
    public uint dmICMMethod; public uint dmICMIntent; public uint dmMediaType; public uint dmDitherType;
    public uint dmReserved1; public uint dmReserved2; public uint dmPanningWidth; public uint dmPanningHeight;
  }

  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
  public struct DISPLAY_DEVICEW {
    public int cb;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string DeviceName;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string DeviceString;
    public int StateFlags;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string DeviceID;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)] public string DeviceKey;
  }

  const uint DISPLAY_DEVICE_ATTACHED_TO_DESKTOP = 0x1;
  const uint DISPLAY_DEVICE_PRIMARY_DEVICE = 0x4;
  const uint CDS_TEST = 0x2;
  const uint CDS_UPDATEREGISTRY = 0x1;

  [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
  static extern bool EnumDisplayDevicesW(string lpDevice, uint iDevNum, ref DISPLAY_DEVICEW lpDisplayDevice, uint dwFlags);

  [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
  public static extern bool EnumDisplaySettingsW(string lpszDeviceName, int iModeNum, ref DEVMODEW lpDevMode);

  [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
  public static extern int ChangeDisplaySettingsExW(string lpszDeviceName, ref DEVMODEW lpDevMode, IntPtr hwnd, uint dwflags, IntPtr lParam);

  public sealed class DisplayInfo {
    public string DeviceName;
    public string DeviceString;
    public bool Attached;
    public bool Primary;
    public uint CurrentWidth;
    public uint CurrentHeight;
    public uint CurrentHz;
  }

  public static List<DisplayInfo> GetDisplays() {
    var list = new List<DisplayInfo>();
    var d = new DISPLAY_DEVICEW();
    d.cb = Marshal.SizeOf(typeof(DISPLAY_DEVICEW));
    uint i = 0;
    while (EnumDisplayDevicesW(null, i, ref d, 0)) {
      var info = new DisplayInfo();
      info.DeviceName = d.DeviceName;
      info.DeviceString = d.DeviceString;
      info.Attached = (d.StateFlags & DISPLAY_DEVICE_ATTACHED_TO_DESKTOP) != 0;
      info.Primary = (d.StateFlags & DISPLAY_DEVICE_PRIMARY_DEVICE) != 0;
      var dm = new DEVMODEW();
      dm.dmSize = (ushort)Marshal.SizeOf(typeof(DEVMODEW));
      if (EnumDisplaySettingsW(d.DeviceName, -1, ref dm)) {
        info.CurrentWidth = dm.dmPelsWidth;
        info.CurrentHeight = dm.dmPelsHeight;
        info.CurrentHz = dm.dmDisplayFrequency;
      }
      list.Add(info);
      d = new DISPLAY_DEVICEW();
      d.cb = Marshal.SizeOf(typeof(DISPLAY_DEVICEW));
      i++;
    }
    return list;
  }

  public static bool FindMode(string device, uint width, uint height, out DEVMODEW best) {
    best = new DEVMODEW();
    uint bestHz = 0;
    bool found = false;
    for (int i = 0; i < 5000; i++) {
      var dm = new DEVMODEW();
      dm.dmSize = (ushort)Marshal.SizeOf(typeof(DEVMODEW));
      if (!EnumDisplaySettingsW(device, i, ref dm)) break;
      if (dm.dmPelsWidth == width && dm.dmPelsHeight == height && dm.dmBitsPerPel == 32) {
        if (!found || dm.dmDisplayFrequency > bestHz) {
          best = dm;
          bestHz = dm.dmDisplayFrequency;
          found = true;
        }
      }
    }
    return found;
  }

  public static int ApplyMode(string device, ref DEVMODEW mode) {
    int test = ChangeDisplaySettingsExW(device, ref mode, IntPtr.Zero, CDS_TEST, IntPtr.Zero);
    if (test != 0) return test;
    return ChangeDisplaySettingsExW(device, ref mode, IntPtr.Zero, CDS_UPDATEREGISTRY, IntPtr.Zero);
  }
}
'@ -Language CSharp
}

function Get-PrimaryDisplay {
  [DispTools]::GetDisplays() | Where-Object { $_.Primary -and $_.Attached } | Select-Object -First 1
}

function Set-PrimaryResolution {
  param([int]$Width = 2560, [int]$Height = 1440)

  $p = Get-PrimaryDisplay
  if (-not $p) { return [pscustomobject]@{ ok = $false; changed = $false; reason = 'no-primary' } }
  if ($p.CurrentWidth -eq $Width -and $p.CurrentHeight -eq $Height) {
    return [pscustomobject]@{ ok = $true; changed = $false; device = $p.DeviceName; from = "$($p.CurrentWidth)x$($p.CurrentHeight)"; to = "$($p.CurrentWidth)x$($p.CurrentHeight)" }
  }

  $mode = New-Object 'DispTools+DEVMODEW'
  if (-not [DispTools]::FindMode($p.DeviceName, $Width, $Height, [ref]$mode)) {
    return [pscustomobject]@{ ok = $false; changed = $false; device = $p.DeviceName; reason = 'no-mode'; from = "$($p.CurrentWidth)x$($p.CurrentHeight)" }
  }

  $result = [DispTools]::ApplyMode($p.DeviceName, [ref]$mode)
  if ($result -ne 0) {
    return [pscustomobject]@{ ok = $false; changed = $false; device = $p.DeviceName; reason = "apply=$result"; from = "$($p.CurrentWidth)x$($p.CurrentHeight)" }
  }

  Start-Sleep -Milliseconds 250
  $after = Get-PrimaryDisplay
  return [pscustomobject]@{
    ok = ([bool]$after -and $after.CurrentWidth -eq $Width -and $after.CurrentHeight -eq $Height)
    changed = $true
    device = $p.DeviceName
    from = "$($p.CurrentWidth)x$($p.CurrentHeight)@$($p.CurrentHz)"
    to = if ($after) { "$($after.CurrentWidth)x$($after.CurrentHeight)@$($after.CurrentHz)" } else { "$($Width)x$($Height)" }
  }
}
