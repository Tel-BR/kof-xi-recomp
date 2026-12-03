# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
# Samples per-thread CPU of ps2EntryRunner between two instants in the middle of a run (issue #8 profile).
param([int]$StartAfter = 100, [int]$Window = 60, [string]$Out = "threads.txt")
Add-Type -Namespace W -Name K -MemberDefinition @'
[DllImport("kernel32.dll")] public static extern IntPtr OpenThread(uint access, bool inherit, uint id);
[DllImport("kernel32.dll")] public static extern int GetThreadDescription(IntPtr h, out IntPtr name);
[DllImport("kernel32.dll")] public static extern bool CloseHandle(IntPtr h);
'@
function Snap($p) {
    $p.Refresh(); $m = @{}
    foreach ($t in $p.Threads) {
        $name = ''
        $h = [W.K]::OpenThread(0x800, $false, [uint32]$t.Id)
        if ($h -ne [IntPtr]::Zero) {
            $ptr = [IntPtr]::Zero
            if ([W.K]::GetThreadDescription($h, [ref]$ptr) -ge 0 -and $ptr -ne [IntPtr]::Zero) { $name = [Runtime.InteropServices.Marshal]::PtrToStringUni($ptr) }
            [void][W.K]::CloseHandle($h)
        }
        $m[$t.Id] = @{ cpu = $t.TotalProcessorTime.TotalMilliseconds; name = $name }
    }
    $m
}
$p = $null
while (-not $p) { $p = Get-Process ps2EntryRunner -ErrorAction SilentlyContinue | Select-Object -First 1; Start-Sleep -Milliseconds 500 }
$t0 = Get-Date
Start-Sleep -Seconds $StartAfter
$a = Snap $p; $ta = Get-Date
Start-Sleep -Seconds $Window
$b = Snap $p; $tb = Get-Date
$wall = ($tb - $ta).TotalMilliseconds
$rows = foreach ($id in $b.Keys) {
    $before = if ($a.ContainsKey($id)) { $a[$id].cpu } else { 0 }
    [pscustomobject]@{ Tid = $id; Name = $b[$id].name; CpuPct = [math]::Round(100 * ($b[$id].cpu - $before) / $wall, 1) }
}
$lines = @("window_seconds=$([math]::Round($wall/1000,1)) start_after=$StartAfter threads=$($b.Count)")
$lines += ($rows | Sort-Object CpuPct -Descending | Select-Object -First 14 | ForEach-Object { "{0,6} {1,-28} {2,5}%" -f $_.Tid, $_.Name, $_.CpuPct })
$lines += "total_process_cpu_pct=" + [math]::Round(100 * (($rows | Measure-Object CpuPct -Sum).Sum) / 100, 1)
$lines | Set-Content $Out
