# Seeds a first data batch, public sources and trains the classifier baselines.
. "$PSScriptRoot\config.ps1"
Set-Location $OpsMindRoot
uv run python backend/manage.py generate_data --batch batch-001 --incidents 40 --tickets 60
uv run python backend/manage.py fetch_public_docs
uv run python backend/manage.py train_classifiers
Write-Host "Done. Try: uv run python backend/manage.py investigate --incident INC-1001" -ForegroundColor Green
