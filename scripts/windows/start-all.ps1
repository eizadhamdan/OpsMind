# Starts every OpsMind process in its own PowerShell window.
. "$PSScriptRoot\config.ps1"
Ensure-DjangoSecret
$envFile = Join-Path $OpsMindRoot ".env"
$useCelery = (Select-String -Path $envFile -Pattern '^USE_CELERY=true' -Quiet)
$processManifestPath = Join-Path $OpsMindRoot ".opsmind-processes.json"
$script:launchedProcesses = @()

if (Test-Path $processManifestPath) {
  $previousManifest = Get-Content -Path $processManifestPath -Raw | ConvertFrom-Json
  if ($previousManifest.version -ne 1 -or $null -eq $previousManifest.processes) {
    throw "Invalid OpsMind process manifest at $processManifestPath. Remove it only after confirming no OpsMind processes are running."
  }
  $script:launchedProcesses = @($previousManifest.processes)
}

function Save-ProcessManifest {
  $manifest = @{ version = 1; processes = @($script:launchedProcesses) } | ConvertTo-Json -Depth 4
  [System.IO.File]::WriteAllText($processManifestPath, $manifest, (New-Object System.Text.UTF8Encoding($false)))
}

function Start-Win($title, $cmd) {
  $process = Start-Process powershell -PassThru -ArgumentList "-NoExit", "-Command", "`$host.UI.RawUI.WindowTitle='$title'; Set-Location '$OpsMindRoot'; $cmd"
  $script:launchedProcesses += [pscustomobject]@{
    processId = $process.Id
    processName = "$($process.ProcessName).exe"
    startTimeUtc = $process.StartTime.ToUniversalTime().ToString("o")
  }
  try {
    Save-ProcessManifest
  } catch {
    $manifestError = $_
    try {
      Stop-Process -Id $process.Id -Force -ErrorAction Stop
    } catch {
      Write-Error "Could not clean up untracked process with PID $($process.Id): $($_.Exception.Message)"
    }
    throw $manifestError
  }
}

function Wait-ForBackend {
  param([int]$TimeoutSeconds = 30)

  $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
  do {
    $connection = New-Object System.Net.Sockets.TcpClient
    try {
      $connection.Connect("127.0.0.1", 8000)
      return
    } catch [System.Net.Sockets.SocketException] {
      Start-Sleep -Milliseconds 500
    } finally {
      $connection.Dispose()
    }
  } while ((Get-Date) -lt $deadline)

  throw "Django backend did not start listening on 127.0.0.1:8000 within $TimeoutSeconds seconds. Check the backend PowerShell window."
}

if (Test-Path $QdrantExe) { Start-Win "qdrant" "Set-Location (Split-Path '$QdrantExe'); & '$QdrantExe'" } else { Write-Host "Qdrant exe not found ($QdrantExe): set QDRANT_URL= (empty) to use embedded mode" -ForegroundColor Yellow }
if (Test-Path $MinioExe)  { Start-Win "minio" "& '$MinioExe' server '$MinioDataDir' --console-address :9001" } else { Write-Host "MinIO not found: set STORAGE_BACKEND=filesystem" -ForegroundColor Yellow }
if (Test-Path "$Neo4jHome\bin\neo4j.bat") { Start-Win "neo4j" "& '$Neo4jHome\bin\neo4j.bat' console" } else { Write-Host "Neo4j not found at $Neo4jHome (start Neo4j Desktop yourself, or set NEO4J_ENABLED=false)" -ForegroundColor Yellow }

Start-Win "phoenix"  "uv run --extra phoenix phoenix serve"
Start-Sleep -Seconds 4
Start-Win "backend"  "uv run uvicorn opsmind.asgi:application --app-dir backend --host 127.0.0.1 --port 8000"
Wait-ForBackend
if ($useCelery) {
  Start-Win "worker" "Set-Location backend; uv run celery -A opsmind worker -P solo -l info"
  Start-Win "beat"   "Set-Location backend; uv run celery -A opsmind beat -l info"
}
Start-Win "frontend" "Set-Location frontend; npm run dev"
Write-Host "Open http://localhost:5173  (Phoenix: http://localhost:6006, MinIO console: http://localhost:9001, Neo4j: http://localhost:7474)" -ForegroundColor Green
