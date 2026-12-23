# Copies the server's backups to this PC and checks each copy. Setup: docs/DEPLOY.md.
param(
  [Parameter(Mandatory)] [string] $Server,
  [Parameter(Mandatory)] [string] $Key,
  [Parameter(Mandatory)] [string] $Folder,
  [int] $Keep = 60,
  [int] $WarnAfterDays = 3
)
$ErrorActionPreference = 'Stop'
$remote = '/var/backups/intrafleet'
$pattern = '^20\d\d-\d\d-\d\d_\d{6}$'
$options = '-i', $Key, '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=20', '-o', 'ServerAliveInterval=10', '-o', 'ServerAliveCountMax=3'
New-Item -ItemType Directory -Force $Folder | Out-Null
$log = Join-Path $Folder 'fetch.log'
function Write-Log($text) { "$(Get-Date -Format s) $text" | Tee-Object -FilePath $log -Append }
function Get-Backups { @(Get-ChildItem $Folder -Directory | Where-Object Name -match $pattern | Sort-Object Name -Descending) }

$failed = $false
try {
  # -n: without a window, ssh would otherwise wait for keyboard input for ever.
  $names = @(ssh.exe -n @options $Server "ls $remote" | Where-Object { $_ -match $pattern })
  if ($LASTEXITCODE) { throw 'could not reach the server' }
  $new = @($names | Where-Object { -not (Test-Path (Join-Path $Folder $_)) })
  $problems = @()
  foreach ($name in $new) {
    # One bad backup must not stop the newer ones from being copied.
    try {
      $partial = Join-Path $Folder '.partial'
      if (Test-Path $partial) { Remove-Item $partial -Recurse -Force }
      scp.exe -q -r @options "${Server}:$remote/$name" $partial
      if ($LASTEXITCODE) { throw "could not copy $name" }
      $sums = @(Get-Content (Join-Path $partial 'SHA256SUMS'))
      if ($sums.Count -lt 2) { throw "$name is incomplete" }
      foreach ($line in $sums) {
        $hash, $file = $line -split '\s+\*?', 2
        if ((Get-FileHash (Join-Path $partial $file) -Algorithm SHA256).Hash -ne $hash) { throw "$name/$file is damaged" }
      }
      Rename-Item $partial $name
    } catch { $problems += "$_" }
  }
  if ($problems) { throw ($problems -join '; ') }
  Get-Backups | Select-Object -Skip $Keep | Remove-Item -Recurse -Force
  Write-Log "ok, $($new.Count) new, newest $((Get-Backups | Select-Object -First 1).Name)"
} catch {
  $failed = $true
  Write-Log "FAILED: $_"
}

# Speak up when there is no recent backup here, whether the server or this copy is at fault.
$newest = Get-Backups | Select-Object -First 1
$limit = (Get-Date).ToUniversalTime().AddDays(-$WarnAfterDays).ToString('yyyy-MM-dd_HHmmss')
if (-not $newest -or $newest.Name -lt $limit) {
  $last = if ($newest) { $newest.Name.Substring(0, 10) } else { 'never' }
  (New-Object -ComObject WScript.Shell).Popup("No new Intrafleet backup has reached this PC lately (last: $last). Details: $log", 300, 'Intrafleet backups', 48) | Out-Null
}
exit [int]$failed
