# Compila la versión distribuible para Windows x64:
#   1. pruebas  2. PyInstaller (carpeta)  3. instalador Inno Setup  4. SHA-256
#
#   powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
#
# Requisitos: haber ejecutado scripts\setup_dev.ps1 e instalar Inno Setup 6
# (https://jrsoftware.org/isinfo.php). El modelo NO se incluye en el instalador
# (su licencia no permite redistribuirlo con seguridad): la app lo descarga.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "Ejecuta antes scripts\setup_dev.ps1" }

Write-Host "== Pruebas ==" -ForegroundColor Cyan
& $py -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Las pruebas fallaron; no se compila." }

Write-Host "== Licencias (desde los paquetes instalados) ==" -ForegroundColor Cyan
& $py scripts\collect_licenses.py
New-Item -ItemType Directory -Force LICENSES\pyside6 | Out-Null
Invoke-WebRequest https://www.gnu.org/licenses/lgpl-3.0.txt -OutFile LICENSES\pyside6\LGPL-3.0.txt
Invoke-WebRequest https://www.gnu.org/licenses/gpl-3.0.txt -OutFile LICENSES\pyside6\GPL-3.0.txt

Write-Host "== PyInstaller ==" -ForegroundColor Cyan
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
& $py -m PyInstaller packaging\separa.spec --noconfirm --clean
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falló." }

# Comprobación: el ejecutable arranca el motor y responde.
$status = & ".\dist\SeparaStudio\SeparaEngine.exe" --engine status
Write-Host $status
if (-not ($status -match '"type": "status"')) { throw "El motor empaquetado no responde." }

# Ningún modelo dentro de la distribución (fail-closed).
$th = Get-ChildItem -Recurse dist\SeparaStudio -Include *.th, *.safetensors -ErrorAction SilentlyContinue
if ($th) { throw "Se encontraron pesos de modelo dentro de dist: $($th.FullName -join ', ')" }

Write-Host "== Instalador ==" -ForegroundColor Cyan
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (Test-Path $iscc) {
    & $iscc packaging\installer.iss
} else {
    Write-Warning "Inno Setup no está instalado: se omite el instalador (la carpeta dist\SeparaStudio funciona como portable)."
}

Write-Host "== SHA-256 ==" -ForegroundColor Cyan
New-Item -ItemType Directory -Force dist\release | Out-Null
Compress-Archive -Path dist\SeparaStudio -DestinationPath dist\release\SeparaStudio-portable-x64.zip -Force
Get-ChildItem dist\release -File | ForEach-Object {
    $h = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower()
    "$h  $($_.Name)"
} | Tee-Object dist\release\SHA256SUMS.txt
Write-Host "Artefactos en dist\release" -ForegroundColor Green
