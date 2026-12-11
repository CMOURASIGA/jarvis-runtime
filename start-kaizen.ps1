param([switch]$Diagnostico)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot 'openjarvis')
$env:KAIZEN_LOCAL_PROFILE = '1'
$env:OPENJARVIS_NO_UPDATE_CHECK = '1'
$env:HF_HUB_OFFLINE = '1'
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw 'uv nao encontrado. Instale ou ajuste PATH antes de iniciar.' }
if (-not (Test-Path '.venv\Scripts\python.exe')) { throw 'Ambiente Python ausente. Execute uv sync --extra dev --extra server --extra memory-pdf.' }
uv run --no-sync python scripts/kaizen_rc1_diagnostic.py
if ($LASTEXITCODE -ne 0) { throw 'Diagnostico encontrou impedimento. Consulte as linhas FAIL acima.' }
if ($Diagnostico) { return }
Write-Host 'Kaizen local: http://127.0.0.1:8000'
uv run --no-sync python -c "from openjarvis.cli import main; main()" serve --host 127.0.0.1 --port 8000 --engine ollama --model gemma3:4b --agent simple
if ($LASTEXITCODE -ne 0) { throw 'Backend encerrou com erro. Consulte a mensagem acima.' }
