# Compila WZ Switch como un unico WZSwitch.exe (PyInstaller, onefile, sin consola).
# Uso: powershell -ExecutionPolicy Bypass -File scripts\compilar.ps1

$ErrorActionPreference = 'Stop'

$raiz = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $raiz

function Salir-ConError {
    param([string]$Mensaje, [int]$Codigo = 1)
    Write-Host "ERROR: $Mensaje" -ForegroundColor Red
    exit $Codigo
}

# 1. Entorno virtual con Python y dependencias de desarrollo.
$python = Join-Path $raiz '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    Salir-ConError ("No existe .venv\Scripts\python.exe. Crea el entorno con:`n" +
        "  python -m venv .venv`n" +
        "  .venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt")
}

# 2. Instalador oficial de Equalizer APO incluido en vendor\ (nunca se descarga).
$vendor = Join-Path $raiz 'vendor'
$instaladores = @()
if (Test-Path -LiteralPath $vendor -PathType Container) {
    $instaladores = @(Get-ChildItem -LiteralPath $vendor -Filter 'EqualizerAPO*.exe' -File |
        Sort-Object Name)
}
if ($instaladores.Count -eq 0) {
    Salir-ConError ("Falta el instalador de Equalizer APO en vendor\. Descargalo del sitio " +
        "oficial (https://sourceforge.net/projects/equalizerapo/) y colocalo en " +
        "vendor\EqualizerAPO-x64-1.4.2.exe; este script no lo descarga.")
}
$instalador = $instaladores[0]
if ($instalador.Length -le 1MB) {
    Salir-ConError ("El instalador $($instalador.Name) parece incompleto (pesa menos de 1 MB).")
}
$hashInstalador = (Get-FileHash -LiteralPath $instalador.FullName -Algorithm SHA256).Hash.ToLower()
Write-Host "Instalador: $($instalador.FullName)"
Write-Host "Tamano: $([math]::Round($instalador.Length / 1MB, 2)) MB"
Write-Host "SHA-256: $hashInstalador"

$sumas = Join-Path $vendor 'SHA256SUMS.txt'
if (Test-Path -LiteralPath $sumas -PathType Leaf) {
    $esperado = $null
    foreach ($linea in (Get-Content -LiteralPath $sumas -Encoding UTF8)) {
        $partes = $linea.Trim() -split '\s+'
        if ($partes.Count -ge 2 -and $partes[-1].ToLower() -eq $instalador.Name.ToLower()) {
            $esperado = $partes[0].ToLower()
            break
        }
    }
    if ($null -ne $esperado) {
        if ($esperado -ne $hashInstalador) {
            Salir-ConError ("El instalador no coincide con SHA256SUMS.txt (archivo danado o no oficial).")
        }
        Write-Host "SHA-256 verificado contra vendor\SHA256SUMS.txt."
    }
}

# 3. Licencias y README que se empaquetan junto con el ejecutable.
foreach ($requerido in @('LICENCIA.txt', 'vendor\LICENCIA-EqualizerAPO.txt', 'README.md')) {
    $rutaReq = Join-Path $raiz $requerido
    if (-not (Test-Path -LiteralPath $rutaReq -PathType Leaf)) {
        Salir-ConError "Falta el archivo requerido para el empaquetado: $requerido"
    }
}

# 4. Icono final: si existe no se toca; si falta, se genera.
$icono = Join-Path $raiz 'recursos\wzswitch.ico'
if (-not (Test-Path -LiteralPath $icono -PathType Leaf)) {
    $generador = Join-Path $raiz 'scripts\generar_icono.py'
    if (-not (Test-Path -LiteralPath $generador -PathType Leaf)) {
        Salir-ConError "Falta recursos\wzswitch.ico y no existe scripts\generar_icono.py."
    }
    & $python $generador
    if ($LASTEXITCODE -ne 0) {
        Salir-ConError "No se pudo generar recursos\wzswitch.ico." $LASTEXITCODE
    }
    if (-not (Test-Path -LiteralPath $icono -PathType Leaf)) {
        Salir-ConError "El generador no creo recursos\wzswitch.ico."
    }
}

# 5. PyInstaller en modo onefile y sin consola, con todos los datos necesarios.
$buildDir = Join-Path $raiz 'build'
New-Item -ItemType Directory -Force -Path $buildDir | Out-Null
$pyiArgs = @(
    '-m', 'PyInstaller',
    '--noconfirm', '--clean',
    '--onefile', '--windowed',
    '--name', 'WZSwitch',
    '--icon', $icono,
    '--distpath', (Join-Path $raiz 'dist'),
    '--workpath', $buildDir,
    '--specpath', $buildDir,
    '--paths', $raiz,
    '--add-data', ((Join-Path $raiz 'wzswitch\ui\estilos.qss') + ';wzswitch\ui'),
    '--add-data', ((Join-Path $raiz 'recursos\wzswitch.ico') + ';recursos'),
    '--add-data', ($instalador.FullName + ';vendor'),
    '--add-data', ((Join-Path $raiz 'vendor\LICENCIA-EqualizerAPO.txt') + ';vendor'),
    '--add-data', ((Join-Path $raiz 'LICENCIA.txt') + ';.'),
    '--hidden-import', 'wzswitch.instalacion',
    '--hidden-import', 'wzswitch.registro_apo',
    '--hidden-import', 'wzswitch.ui.bandeja',
    '--exclude-module', 'pytest',
    '--exclude-module', 'tkinter'
)
$iconosDir = Join-Path $raiz 'wzswitch\ui\iconos'
if (Test-Path -LiteralPath $iconosDir -PathType Container) {
    $archivosIconos = @(Get-ChildItem -LiteralPath $iconosDir -File -Recurse)
    if ($archivosIconos.Count -gt 0) {
        $pyiArgs += @('--add-data', ($iconosDir + ';wzswitch\ui\iconos'))
    }
}
$pyiArgs += (Join-Path $raiz 'wzswitch\__main__.py')

Write-Host "Compilando con PyInstaller..."
& $python @pyiArgs
if ($LASTEXITCODE -ne 0) {
    Salir-ConError "PyInstaller termino con codigo $LASTEXITCODE." $LASTEXITCODE
}

# 6. Verificacion del resultado.
$exe = Join-Path $raiz 'dist\WZSwitch.exe'
if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) {
    Salir-ConError "PyInstaller no genero dist\WZSwitch.exe."
}
$itemExe = Get-Item -LiteralPath $exe
$hashExe = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLower()
Write-Host "Listo: $exe"
Write-Host ("Tamano: {0:N1} MB" -f ($itemExe.Length / 1MB))
Write-Host "SHA-256: $hashExe"
exit 0
