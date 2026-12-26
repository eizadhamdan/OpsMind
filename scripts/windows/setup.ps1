# One-time setup. Run from any PowerShell window:  .\scripts\windows\setup.ps1
$ErrorActionPreference = "Stop"
. "$PSScriptRoot\config.ps1"
Set-Location $OpsMindRoot

function Need($cmd, $hint) {
  if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { Write-Host "Missing '$cmd' -> $hint" -ForegroundColor Yellow; return $false }
  return $true
}
$ok = $true
$ok = (Need "uv"   "powershell -ExecutionPolicy ByPass -c `"irm https://astral.sh/uv/install.ps1 | iex`"") -and $ok
$ok = (Need "node" "install Node.js LTS from nodejs.org") -and $ok
$ok = (Need "psql" "install PostgreSQL 16 (EDB installer) and add its bin folder to PATH") -and $ok
if (-not $ok) { throw "Install the missing prerequisites and re-run." }

if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env"; Write-Host "Created .env - add GEMINI_API_KEY before starting." -ForegroundColor Cyan }
Ensure-DjangoSecret

Write-Host "Creating PostgreSQL role and database (you will be asked for the 'postgres' password)..."
psql -U postgres -h localhost -f "$PSScriptRoot\create-database.sql"

Write-Host "Installing Python dependencies with uv (Python 3.12+)..."
uv sync --extra phoenix
Write-Host "Migrating database..."
uv run python backend/manage.py migrate
uv run python backend/manage.py bootstrap

Write-Host "Installing frontend dependencies..."
Push-Location frontend; npm install; Pop-Location
Write-Host "Setup complete. Start everything with .\scripts\windows\start-all.ps1" -ForegroundColor Green
