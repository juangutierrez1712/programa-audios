# Prepara el entorno de desarrollo en Windows.
#   powershell -ExecutionPolicy Bypass -File scripts\setup_dev.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\setup_dev.ps1 -Gpu   (NVIDIA)
param([switch]$Gpu)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "No se encuentra el lanzador 'py'. Instala Python 3.12 x64 desde https://www.python.org/downloads/windows/"
}
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --upgrade pip
if ($Gpu) {
    # Variante CUDA de PyTorch (ajusta cu12x a la que indique pytorch.org para tu driver).
    & $py -m pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cu128
}
& $py -m pip install -r requirements-dev.txt
& $py -m pytest -q
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Warning "Alguna prueba falló. Copia el bloque FAILURES de arriba y compártelo."
    exit 1
}
Write-Host ""
Write-Host "Listo. Ejecuta la app con:  .\.venv\Scripts\python.exe -m separa" -ForegroundColor Green
Write-Host "Descarga el modelo (una vez): .\.venv\Scripts\python.exe -m separa --engine install-model"
