# dedupe_links.ps1 -Root DIR -Plan FILE [-Ext .map,.cdi,.iso] [-MinMB 16] [-Apply -Manifest FILE]
# Without -Apply: read only. Finds files of the given types that are byte identical (same length, same SHA-256) and writes a plan
#   (tab separated: hash, length, lastwrite ticks, master path, duplicate path). Files that are already hard links of each other are skipped.
# With -Apply: for each plan line whose two files still have the planned length and time, the duplicate is renamed aside, a hard link to the
#   master is created under its name, the link is checked, and only then the set-aside copy is removed. Nothing is deleted from view: every path
#   stays and reads the same bytes. The manifest lists every path that became a link (to undo: copy the file over its own name).
param([string]$Root, [string]$Plan, [string[]]$Ext = @('.map','.cdi','.iso'), [int]$MinMB = 16, [switch]$Apply, [string]$Manifest)
$Ext = @($Ext | ForEach-Object { $_ -split ";" } | Where-Object { $_ })   # -File passes one string: types separated by ";"
Add-Type @"
using System; using System.Runtime.InteropServices; using Microsoft.Win32.SafeHandles;
public static class DL {
  [StructLayout(LayoutKind.Sequential)] public struct BHFI { public uint attr; public long c; public long a; public long w; public uint vol; public uint sizeHigh; public uint sizeLow; public uint links; public uint idxHigh; public uint idxLow; }
  [DllImport("kernel32.dll", SetLastError=true, CharSet=CharSet.Unicode)] static extern SafeFileHandle CreateFileW(string n, uint acc, uint share, IntPtr sec, uint disp, uint flags, IntPtr t);
  [DllImport("kernel32.dll", SetLastError=true)] static extern bool GetFileInformationByHandle(SafeFileHandle h, out BHFI i);
  [DllImport("kernel32.dll", SetLastError=true, CharSet=CharSet.Unicode)] public static extern bool CreateHardLinkW(string newName, string existing, IntPtr sec);
  public static ulong Id(string p) { using (var h = CreateFileW(@"\\?\" + p, 0, 7, IntPtr.Zero, 3, 0x02000000, IntPtr.Zero)) { if (h.IsInvalid) return 0; BHFI i; if (!GetFileInformationByHandle(h, out i)) return 0; return ((ulong)i.idxHigh << 32) | i.idxLow; } }
}
"@
function Walk($dir) {
  try { foreach ($f in [System.IO.Directory]::GetFiles($dir)) { $f } } catch {}
  try { foreach ($d in [System.IO.Directory]::GetDirectories($dir)) { $di = New-Object System.IO.DirectoryInfo $d; if (($di.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -eq 0) { Walk $d } } } catch {}
}
if (-not $Apply) {
  $bySize = @{}
  foreach ($f in (Walk $Root)) { try { $fi = New-Object System.IO.FileInfo $f } catch { continue }
    if ($fi.Length -ge $MinMB * 1MB -and $Ext -contains $fi.Extension.ToLower()) { if (-not $bySize.ContainsKey($fi.Length)) { $bySize[$fi.Length] = New-Object System.Collections.ArrayList }; [void]$bySize[$fi.Length].Add($fi) } }
  $lines = New-Object System.Collections.ArrayList; $save = 0.0; $hashed = 0
  $sha = [System.Security.Cryptography.SHA256]::Create()
  foreach ($len in $bySize.Keys) { $grp = $bySize[$len]; if ($grp.Count -lt 2) { continue }
    $byHash = @{}
    foreach ($fi in $grp) { try { $s = [System.IO.File]::Open($fi.FullName, 'Open', 'Read', 'ReadWrite'); $h = [BitConverter]::ToString($sha.ComputeHash($s)).Replace('-',''); $s.Close(); $hashed++ } catch { continue }
      if (-not $byHash.ContainsKey($h)) { $byHash[$h] = New-Object System.Collections.ArrayList }; [void]$byHash[$h].Add($fi) }
    foreach ($h in $byHash.Keys) { $same = $byHash[$h]; if ($same.Count -lt 2) { continue }
      $m = $same[0]; $mid = [DL]::Id($m.FullName)
      for ($i = 1; $i -lt $same.Count; $i++) { $d = $same[$i]; if ($mid -ne 0 -and [DL]::Id($d.FullName) -eq $mid) { continue }
        [void]$lines.Add(("{0}`t{1}`t{2}`t{3}`t{4}" -f $h, $len, $d.LastWriteTimeUtc.Ticks, $m.FullName, $d.FullName)); $save += $len } } }
  [System.IO.File]::WriteAllLines($Plan, [string[]]$lines)
  "plan: {0} duplicates of {1} hashed files, {2:N1} GB to free; written to {3}" -f $lines.Count, $hashed, ($save/1GB), $Plan
} else {
  $done = 0; $freed = 0.0; $skip = 0; $out = New-Object System.Collections.ArrayList
  [void]$out.Add("Hard link dedupe $(Get-Date -Format 'yyyy-MM-dd HH:mm') under $Root (owner 2026-11-19: make space). Byte identical copies (SHA-256) now share one stored file; every path below still exists and reads the same bytes. To undo one: copy the file to a new name, delete the path, rename the copy. Columns: sha256, bytes, original last write (UTC), kept file, path that became a link.")
  foreach ($l in [System.IO.File]::ReadAllLines($Plan)) { $p = $l.Split("`t"); $h=$p[0]; $len=[int64]$p[1]; $ticks=[int64]$p[2]; $m=$p[3]; $d=$p[4]
    try { $mf = New-Object System.IO.FileInfo $m; $df = New-Object System.IO.FileInfo $d } catch { $skip++; continue }
    if (-not $mf.Exists -or -not $df.Exists -or $mf.Length -ne $len -or $df.Length -ne $len -or $df.LastWriteTimeUtc.Ticks -ne $ticks) { $skip++; continue }
    $tmp = $d + '.ddtmp'
    try { [System.IO.File]::Move($d, $tmp) } catch { $skip++; continue }
    if ([DL]::CreateHardLinkW('\\?\' + $d, '\\?\' + $m, [IntPtr]::Zero) -and (Test-Path -LiteralPath $d) -and ((New-Object System.IO.FileInfo $d).Length -eq $len)) {
      [System.IO.File]::Delete($tmp); $done++; $freed += $len
      [void]$out.Add(("{0}`t{1}`t{2}`t{3}`t{4}" -f $h, $len, ([DateTime]$ticks).ToString('yyyy-MM-dd HH:mm:ss'), $m, $d))
    } else { if (-not (Test-Path -LiteralPath $d)) { [System.IO.File]::Move($tmp, $d) }; $skip++ }
  }
  [System.IO.File]::WriteAllLines($Manifest, [string[]]$out)
  "applied: {0} paths linked, {1:N1} GB freed, {2} skipped; manifest {3}" -f $done, ($freed/1GB), $skip, $Manifest
}
