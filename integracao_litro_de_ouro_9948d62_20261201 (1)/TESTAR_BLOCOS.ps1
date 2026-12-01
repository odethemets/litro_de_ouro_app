param([string]$Raiz = "C:\litro_de_ouro")
$ErrorActionPreference = "Stop"
Push-Location (Join-Path $Raiz "back_end")
try {
    $pythonProjeto = Join-Path (Get-Location) "venv\Scripts\python.exe"
    foreach ($teste in @("test_importadores_seed.py", "test_infra_banco.py", "test_completar_catalogo_osm.py", "test_osm_bbox_consulta_unica.py", "test_osm_batch.py")) {
        & $pythonProjeto -B -m unittest discover -s tests -p $teste -v
        if ($LASTEXITCODE -ne 0) { throw "Falha: $teste" }
    }
    & $pythonProjeto -B tests/test_ia.py
    if ($LASTEXITCODE -ne 0) { throw "Falha no script OCR." }
} finally { Pop-Location }
