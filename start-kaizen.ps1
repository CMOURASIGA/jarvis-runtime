$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot 'openjarvis')
$env:KAIZEN_LOCAL_PROFILE = '1'
$env:OPENJARVIS_NO_UPDATE_CHECK = '1'
$env:HF_HUB_OFFLINE = '1'
uv run --no-sync python -c "from openjarvis.cli import main; main()" serve --host 127.0.0.1 --port 8000 --engine ollama --model gemma3:4b --agent simple
