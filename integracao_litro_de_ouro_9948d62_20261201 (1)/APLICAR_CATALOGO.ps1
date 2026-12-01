param([Parameter(Mandatory=$true)][string]$Plano, [Parameter(Mandatory=$true)][string]$SHA256, [string]$Raiz = "C:\litro_de_ouro", [int]$AdminId = 30001)
$ErrorActionPreference = "Stop"
$planoLdo = (Resolve-Path -LiteralPath $Plano).Path
if ($SHA256 -notmatch "^[0-9a-fA-F]{64}$") { throw "Informe o hash de 64 caracteres da previa revisada." }
Push-Location (Join-Path $Raiz "back_end")
try {
    $instanteLdo = Get-Date -Format "yyyyMMdd-HHmmss"
    $backupLdo = "relatorios\eletro-antes-" + $instanteLdo + ".json"
    $relatorioLdo = "relatorios\eletro-aplicacao-" + $instanteLdo + ".json"
    & .\venv\Scripts\python.exe -B scripts/importar_catalogo_eletropostos.py --banco litro_de_ouro --admin-id $AdminId --plano $planoLdo --sha256 $SHA256 --backup $backupLdo --relatorio $relatorioLdo --aplicar
    if ($LASTEXITCODE -ne 0) { throw "Aplicacao nao retornou sucesso; confira o status, preserve plano/backup e nao repita automaticamente." }
    Write-Host "Relatorio: $relatorioLdo"
} finally { Pop-Location }
