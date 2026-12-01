param([string]$Raiz = "C:\litro_de_ouro", [int]$AdminId = 30001)
$ErrorActionPreference = "Stop"
Push-Location (Join-Path $Raiz "back_end")
try {
    $instanteLdo = Get-Date -Format "yyyyMMdd-HHmmss"
    $planoLdo = Join-Path (Get-Location) ("relatorios\eletro-plano-" + $instanteLdo + ".json")
    & .\venv\Scripts\python.exe -B scripts/importar_catalogo_eletropostos.py --banco litro_de_ouro --admin-id $AdminId --plano $planoLdo
    if ($LASTEXITCODE -ne 0) { throw "Previa interrompida; confira o JSON de diagnostico." }
    Write-Host "Plano para revisar: $planoLdo"
    Write-Host "SHA256:" (Get-FileHash -Algorithm SHA256 $planoLdo).Hash.ToLowerInvariant()
} finally { Pop-Location }
