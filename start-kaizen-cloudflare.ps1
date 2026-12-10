$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot 'openjarvis')
$env:KAIZEN_LOCAL_PROFILE = '1'
$env:OPENJARVIS_NO_UPDATE_CHECK = '1'
$env:HF_HUB_OFFLINE = '1'
$confirm = Read-Host 'Confirma conta Workers Free, sem plano pago, e piloto apenas com perguntas publicas? Digite SIM'
if ($confirm -cne 'SIM') { return }
$account = Read-Host 'Account ID Cloudflare'
if ($account -notmatch '^[a-fA-F0-9]{32}$') { throw 'Account ID invalido' }
$secure = Read-Host 'Token Workers AI' -AsSecureString
try {
    $env:KAIZEN_CF_ACCOUNT_ID = $account
    $env:KAIZEN_CF_TOKEN = [System.Net.NetworkCredential]::new('', $secure).Password
    $env:KAIZEN_CF_FREE_CONFIRMED = '1'
    uv run --no-sync python -c "from openjarvis.cli import main; main()" serve --host 127.0.0.1 --port 8000 --engine ollama --model gemma3:4b --agent simple
} finally {
    Remove-Item Env:KAIZEN_CF_TOKEN, Env:KAIZEN_CF_ACCOUNT_ID, Env:KAIZEN_CF_FREE_CONFIRMED -ErrorAction SilentlyContinue
    $secure.Dispose()
}
