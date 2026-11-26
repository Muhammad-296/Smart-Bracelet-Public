param(
    [ValidateSet('Install','Watch','Uninstall')][string]$Mode = 'Watch',
    [switch]$DeferStart
)

$ErrorActionPreference = 'Stop'
$installDir = Join-Path $env:LOCALAPPDATA 'STEMDashboard'
$deploymentFile = Join-Path $installDir 'deployment.local.json'
$installedScript = Join-Path $installDir 'Watch-STEMDashboard.ps1'
$stateFile = Join-Path $installDir 'last-boot.txt'
$disabledFile = Join-Path $installDir 'disabled'
$shortcutPath = Join-Path ([Environment]::GetFolderPath('Startup')) 'STEM Dashboard.lnk'
$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'

function Get-FreshBootTime($Report, [double]$Now) {
    if ($null -eq $Report.captured_epoch -or $null -eq $Report.received_ms) { return }
    $captured = [double]$Report.captured_epoch
    $received = [double]$Report.received_ms / 1000
    if ([Math]::Abs($Now - $captured) -gt 5 -or [Math]::Abs($Now - $received) -gt 5) { return }

    $packet = ConvertFrom-Json -InputObject $Report.payload_json
    $device = $packet.device
    if ($packet.device_id -ne 'bracelet-01' -or $packet.demo -or $device.service_state -ne 'active') { return }
    if ($null -eq $device.boot_uptime_s -or $null -eq $device.collected_epoch) { return }
    $uptime = [double]$device.boot_uptime_s
    $collected = [double]$device.collected_epoch
    if ($uptime -lt 0 -or $collected -le $uptime -or [Math]::Abs($captured - $collected) -gt 15) { return }

    # These two diagnostics are sampled together on the Pi.
    return [Math]::Round($collected - $uptime)
}

# Dot-sourcing makes the report check available to local tests.
if ($MyInvocation.InvocationName -eq '.') { return }

if ($Mode -ne 'Uninstall') {
    if (-not (Test-Path -LiteralPath $deploymentFile)) {
        throw "Create $deploymentFile with dashboardUrl and telemetryUrl before starting the watcher."
    }
    $deployment = Get-Content -LiteralPath $deploymentFile -Raw | ConvertFrom-Json
    $dashboardUrl = $deployment.dashboardUrl -as [uri]
    $telemetryUrl = $deployment.telemetryUrl -as [uri]
    if ($dashboardUrl.Scheme -ne 'https' -or $telemetryUrl.Scheme -ne 'https') {
        throw 'The dashboard and telemetry URLs must use HTTPS.'
    }
}

if ($Mode -eq 'Install') {
    New-Item -ItemType Directory -Path $installDir -Force | Out-Null
    if ($PSCommandPath -ne $installedScript) {
        Copy-Item -LiteralPath $PSCommandPath -Destination $installedScript -Force
    }
    $arguments = '-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "' + $installedScript + '"'
    $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcutPath)
    $shortcut.TargetPath = $powershell
    $shortcut.Arguments = $arguments
    $shortcut.WorkingDirectory = $installDir
    $shortcut.Description = 'Open the STEM dashboard when the Raspberry Pi starts uploading'
    $shortcut.Save()
    if (Test-Path -LiteralPath $disabledFile) { Remove-Item -LiteralPath $disabledFile }
    if (-not $DeferStart) {
        Start-Process -FilePath $powershell -ArgumentList $arguments -WindowStyle Hidden
    }
    Write-Host 'Installed for your Windows account. Leave Windows signed in to open the dashboard when the Pi starts uploading.'
    exit 0
}

if ($Mode -eq 'Uninstall') {
    if (Test-Path -LiteralPath $installDir) { New-Item -ItemType File -Path $disabledFile -Force | Out-Null }
    if (Test-Path -LiteralPath $shortcutPath) { Remove-Item -LiteralPath $shortcutPath }
    Write-Host 'Dashboard auto-start disabled.'
    exit 0
}

$sid = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$mutex = [Threading.Mutex]::new($false, "Local\STEMDashboard-$sid")
$locked = $false
try {
    try { $locked = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $locked = $true }
    if (-not $locked) { return }
    $lastBoot = 0.0
    if (Test-Path -LiteralPath $stateFile) {
        [void][double]::TryParse((Get-Content -LiteralPath $stateFile -Raw).Trim(), [ref]$lastBoot)
    }

    while (-not (Test-Path -LiteralPath $disabledFile)) {
        try {
            $report = Invoke-RestMethod -Uri $telemetryUrl -UseBasicParsing -TimeoutSec 6 -Headers @{'Cache-Control'='no-cache'}
            $now = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000
            $boot = Get-FreshBootTime $report $now
            if ($null -ne $boot -and $boot -gt $lastBoot + 3 -and -not (Test-Path -LiteralPath $disabledFile)) {
                Start-Process -FilePath $dashboardUrl
                $lastBoot = $boot
                Set-Content -LiteralPath $stateFile -Value $lastBoot -Encoding ascii
            }
        } catch {
            # The laptop or Pi may be offline. Try again on the next poll.
        }
        Start-Sleep -Seconds 5
    }
} finally {
    if ($locked) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
