# Edit these paths to match where you unpacked the Windows binaries.
$OpsMindRoot   = (Resolve-Path "$PSScriptRoot\..\..").Path
$QdrantExe     = "C:\tools\qdrant\qdrant.exe"
$MinioExe      = "C:\tools\minio\minio.exe"
$MinioDataDir  = "C:\tools\minio\data"
$Neo4jHome     = "C:\tools\neo4j"          # leave as-is if you use Neo4j Desktop instead

function Ensure-DjangoSecret {
  $envPath = Join-Path $OpsMindRoot ".env"
  if (-not (Test-Path $envPath)) { Copy-Item (Join-Path $OpsMindRoot ".env.example") $envPath }

  $contents = [System.IO.File]::ReadAllText($envPath)
  $keyPattern = '(?m)^[ \t]*DJANGO_SECRET_KEY[ \t]*=[^\r\n]*'
  $keyLines = [regex]::Matches($contents, $keyPattern)
  $needsSecret = ($keyLines.Count -eq 0)
  foreach ($keyLine in $keyLines) {
    $value = ($keyLine.Value -replace '^[ \t]*DJANGO_SECRET_KEY[ \t]*=', '').Trim().Trim('"').Trim("'")
    if ([string]::IsNullOrWhiteSpace($value) -or $value -eq "change-me-to-a-long-random-string") {
      $needsSecret = $true
    }
  }
  if (-not $needsSecret) { return }

  $bytes = New-Object byte[] 64
  $random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  try { $random.GetBytes($bytes) } finally { $random.Dispose() }
  $secret = [BitConverter]::ToString($bytes).Replace("-", "").ToLowerInvariant()

  if ($keyLines.Count -gt 0) {
    $contents = [regex]::Replace($contents, $keyPattern, "DJANGO_SECRET_KEY=$secret")
  } else {
    if ($contents.Length -gt 0 -and -not $contents.EndsWith("`n")) { $contents += [Environment]::NewLine }
    $contents += "DJANGO_SECRET_KEY=$secret"
  }
  [System.IO.File]::WriteAllText($envPath, $contents, (New-Object System.Text.UTF8Encoding($false)))
  Write-Host "Generated a random DJANGO_SECRET_KEY in .env." -ForegroundColor Cyan
}
