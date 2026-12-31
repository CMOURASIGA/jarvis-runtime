param([switch]$LocalOnly, [switch]$HabilidadesPiloto)
$ErrorActionPreference = 'Stop'
$root = Join-Path $PSScriptRoot 'openjarvis'
$front = Join-Path $root 'frontend'
foreach ($cmd in @('uv','npm.cmd')) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { throw "$cmd ausente no PATH." }
}
if (-not (Test-Path (Join-Path $root '.venv\Scripts\python.exe'))) { throw 'Ambiente Python ausente.' }
if (-not (Test-Path (Join-Path $front 'node_modules\vite\bin\vite.js'))) { throw 'Dependencias frontend ausentes.' }
foreach ($port in @(8000,5173)) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        throw "Porta $port ocupada. Feche a sessao anterior pelo terminal correspondente. Nenhum processo foi encerrado."
    }
}
$env:KAIZEN_LOCAL_PROFILE = '1'
Remove-Item Env:KAIZEN_HABILIDADES_PILOTO -ErrorAction SilentlyContinue
if ($HabilidadesPiloto) { $env:KAIZEN_HABILIDADES_PILOTO = '1' }
$env:OPENJARVIS_NO_UPDATE_CHECK = '1'
$env:HF_HUB_OFFLINE = '1'
Remove-Item Env:KAIZEN_CF_TOKEN,Env:KAIZEN_CF_ACCOUNT_ID,Env:KAIZEN_CF_FREE_CONFIRMED,Env:KAIZEN_CF_VAULT_ENABLED -ErrorAction SilentlyContinue
if (-not $LocalOnly) { $env:KAIZEN_CF_VAULT_ENABLED = '1' }
$env:OPENJARVIS_VITE_PROXY_TARGET = 'http://127.0.0.1:8000'
$backend = $null
$frontend = $null
function Wait-Local($url,$process) {
    for ($i=0;$i -lt 90;$i++) {
        if ($process.HasExited) { throw "Processo encerrou antes de responder: $url" }
        try {
            $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2 -MaximumRedirection 0
            if ($r.StatusCode -eq 200) { return }
        } catch {}
        Start-Sleep -Seconds 1
    }
    throw "Servico local nao respondeu: $url"
}
try {
    $python = Join-Path $root '.venv\Scripts\python.exe'
    $backend = Start-Process -FilePath $python -ArgumentList @('-c','"from openjarvis.cli import main; main()"','serve','--host','127.0.0.1','--port','8000','--engine','ollama','--model','gemma3:4b','--agent','simple') -WorkingDirectory $root -PassThru -NoNewWindow
    Wait-Local 'http://127.0.0.1:8000/health' $backend
    $node = (Get-Command node -ErrorAction Stop).Source
    $frontend = Start-Process -FilePath $node -ArgumentList @('node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5173','--strictPort') -WorkingDirectory $front -PassThru -NoNewWindow
    Wait-Local 'http://127.0.0.1:5173/' $frontend
    Write-Host 'Kaizen disponivel: http://localhost:5173 (Ctrl+C para encerrar)'
    Start-Process 'http://localhost:5173'
    while (-not $backend.HasExited -and -not $frontend.HasExited) { Start-Sleep -Seconds 1 }
    throw 'Um dos servicos encerrou. Consulte o terminal.'
} finally {
    foreach ($p in @($frontend,$backend)) {
        if ($p -and -not $p.HasExited) { Stop-Process -InputObject $p -ErrorAction SilentlyContinue }
    }
    Remove-Item Env:KAIZEN_CF_VAULT_ENABLED -ErrorAction SilentlyContinue
}
