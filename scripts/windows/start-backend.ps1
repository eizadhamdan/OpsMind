. "$PSScriptRoot\config.ps1"
Set-Location $OpsMindRoot
Ensure-DjangoSecret
uv run uvicorn opsmind.asgi:application --app-dir backend --host 127.0.0.1 --port 8000 --reload --reload-dir backend
