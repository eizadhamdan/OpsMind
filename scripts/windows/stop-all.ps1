. "$PSScriptRoot\config.ps1"

$processManifestPath = Join-Path $OpsMindRoot ".opsmind-processes.json"
$manifestExists = Test-Path $processManifestPath
$records = @()
if ($manifestExists) {
  $manifest = Get-Content -Path $processManifestPath -Raw | ConvertFrom-Json
  if ($manifest.version -ne 1 -or $null -eq $manifest.processes) {
    throw "Invalid OpsMind process manifest at $processManifestPath."
  }
  $records = @($manifest.processes)
}

$processes = @(Get-CimInstance -ClassName Win32_Process)
$rootIds = @{}
foreach ($record in $records) {
  $processId = [int]$record.processId
  $process = $processes | Where-Object { $_.ProcessId -eq $processId } | Select-Object -First 1
  if ($null -eq $process -or $process.Name -ne $record.processName) { continue }

  $created = [System.Management.ManagementDateTimeConverter]::ToDateTime($process.CreationDate).ToUniversalTime()
  $recorded = [DateTime]::Parse($record.startTimeUtc).ToUniversalTime()
  if ([Math]::Abs(($created - $recorded).TotalSeconds) -le 3) {
    $rootIds[$processId] = $true
  }
}

$rootPathPattern = [regex]::Escape($OpsMindRoot)
$startAllCommands = @(
  'qdrant\.exe',
  'minio\.exe\s+server',
  'neo4j\.bat\s+console',
  'uv\s+run.*phoenix\s+serve',
  'uv\s+run.*uvicorn\s+opsmind\.asgi',
  'uv\s+run.*celery\s+-A\s+opsmind',
  'npm\s+run\s+dev'
)
foreach ($process in $processes) {
  if ($process.Name -ne "powershell.exe" -or $process.CommandLine -notmatch $rootPathPattern) { continue }
  if ($startAllCommands | Where-Object { $process.CommandLine -match $_ }) {
    $rootIds[[int]$process.ProcessId] = $true
  }
}

if ($rootIds.Count -eq 0) {
  if ($manifestExists) { Remove-Item -Path $processManifestPath -Force }
  Write-Host "No OpsMind start-all processes found." -ForegroundColor Yellow
  return
}

$depthById = @{}
$pending = New-Object 'System.Collections.Generic.Queue[int]'
foreach ($processId in $rootIds.Keys) {
  $depthById[$processId] = 0
  $pending.Enqueue([int]$processId)
}

while ($pending.Count -gt 0) {
  $parentId = $pending.Dequeue()
  foreach ($process in $processes) {
    $childId = [int]$process.ProcessId
    if ($process.ParentProcessId -eq $parentId -and -not $depthById.ContainsKey($childId)) {
      $depthById[$childId] = $depthById[$parentId] + 1
      $pending.Enqueue($childId)
    }
  }
}

$failures = @()
foreach ($entry in ($depthById.GetEnumerator() | Where-Object { $_.Value -gt 0 } | Sort-Object Value -Descending)) {
  try {
    Stop-Process -Id ([int]$entry.Key) -Force -ErrorAction Stop
  } catch {
    if (Get-Process -Id ([int]$entry.Key) -ErrorAction SilentlyContinue) {
      $failures += "PID $($entry.Key): $($_.Exception.Message)"
    }
  }
}

if ($failures.Count -eq 0) {
  foreach ($processId in $rootIds.Keys) {
    try {
      Stop-Process -Id ([int]$processId) -Force -ErrorAction Stop
    } catch {
      if (Get-Process -Id ([int]$processId) -ErrorAction SilentlyContinue) {
        $failures += "PID $processId`: $($_.Exception.Message)"
      }
    }
  }
}

if ($failures.Count -gt 0) {
  throw "Some OpsMind processes could not be stopped. Run this script again after resolving the errors:`n$($failures -join "`n")"
}

if ($manifestExists) { Remove-Item -Path $processManifestPath -Force }
Write-Host "Stopped all OpsMind start-all processes and released their resources." -ForegroundColor Green
