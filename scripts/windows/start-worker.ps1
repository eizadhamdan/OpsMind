. "$PSScriptRoot\config.ps1"
Set-Location "$OpsMindRoot\backend"
# Windows does not support Celery's prefork pool: use the solo pool (one task at a time per worker).
uv run celery -A opsmind worker -P solo -l info
