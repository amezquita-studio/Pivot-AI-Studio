import os
import zipfile
import subprocess

SOURCE_DIR = os.getcwd()
PAYLOAD_ZIP = "payload.zip"
INSTALL_PS1 = "install.ps1"
BUILD_SED = "build.sed"
OUTPUT_EXE = "Instalar_PivotAI_Studio.exe"

# v1.1.0: no empaquetar archivos de desarrollo, respaldos ni herramientas experimentales
EXCLUDE_DIRS = ['.git', '__pycache__', '_archivo', '_backups', 'experimental', 'dist']
EXCLUDE_FILES = [PAYLOAD_ZIP, INSTALL_PS1, BUILD_SED, OUTPUT_EXE, "build_installer.py", "test.cs", ".env", "config.json", "license.json", "yt_tokens.json", "build_installer_mac.py", "Instalar_PivotAI_Studio_Mac.command", "PivotAI_Studio_Mac.zip", "payload_mac.zip"]

print("1. Zipping folder (this may take a minute due to ffmpeg)...")
with zipfile.ZipFile(PAYLOAD_ZIP, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
    for root, dirs, files in os.walk(SOURCE_DIR):
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
        for f in files:
            if f in EXCLUDE_FILES or f.endswith(".DDF"):
                continue
            # v1.1.0: estados, temporales y registros de la máquina del desarrollador
            if (f.endswith("_state.json") or f in ("intent_vars.json", "error.log", "cut_sequence.xml", "bridge.config.json")
                    or (f.startswith("temp") and (f.endswith(".xml") or f.endswith(".webm")))
                    or f.startswith("audio_temp_") or f.startswith("install_log_")):
                continue
            file_path = os.path.join(root, f)
            arcname = os.path.relpath(file_path, SOURCE_DIR)
            zf.write(file_path, arcname)

print("2. Generating install.ps1...")
ps1_content = """Add-Type -AssemblyName PresentationFramework
Add-Type -AssemblyName System.IO.Compression.FileSystem

$appData = $env:APPDATA
$installDir = Join-Path $appData "PivotAIStudio"
$extensionDir = Join-Path $appData "Adobe\\CEP\\extensions\\com.pivotai.premieremcp"
$zipPath = Join-Path $PSScriptRoot "payload.zip"

try {
    # v1.1.0: quitar el enlace (junction) SIN seguirlo. Remove-Item -Recurse sobre un junction
    # en PowerShell 5 puede borrar el contenido de la carpeta a la que apunta.
    if (Test-Path $extensionDir) {
        $extItem = Get-Item -LiteralPath $extensionDir -Force
        if ($extItem.Attributes -band [IO.FileAttributes]::ReparsePoint) { $extItem.Delete() }
        else { Remove-Item -LiteralPath $extensionDir -Recurse -Force }
    }

    # v1.1.0: conservar llaves, licencia y sesión de YouTube del usuario al reinstalar
    $keepFiles = @("config.json", "license.json", "yt_tokens.json", ".env")
    $backupDir = Join-Path $env:TEMP ("PivotAIStudio_backup_" + [guid]::NewGuid().ToString())
    New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
    foreach ($kf in $keepFiles) {
        $src = Join-Path $installDir $kf
        if (Test-Path -LiteralPath $src) { Copy-Item -LiteralPath $src -Destination (Join-Path $backupDir $kf) -Force }
    }

    if (Test-Path $installDir) { Remove-Item -LiteralPath $installDir -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $installDir | Out-Null

    [System.IO.Compression.ZipFile]::ExtractToDirectory($zipPath, $installDir)

    foreach ($kf in $keepFiles) {
        $bk = Join-Path $backupDir $kf
        if (Test-Path -LiteralPath $bk) { Copy-Item -LiteralPath $bk -Destination (Join-Path $installDir $kf) -Force }
    }
    Remove-Item -LiteralPath $backupDir -Recurse -Force -ErrorAction SilentlyContinue
    
    $cepExtensionsDir = Join-Path $appData "Adobe\\CEP\\extensions"
    if (-not (Test-Path $cepExtensionsDir)) { New-Item -ItemType Directory -Force -Path $cepExtensionsDir | Out-Null }

    $targetJunctionPath = Join-Path $installDir "premiere-mcp-bridge"
    New-Item -ItemType Junction -Path $extensionDir -Target $targetJunctionPath | Out-Null
    
    for ($i = 10; $i -le 16; $i++) {
        $regPath = "HKCU:\\Software\\Adobe\\CSXS.$i"
        if (-not (Test-Path $regPath)) {
            New-Item -Path $regPath -Force | Out-Null
        }
        New-ItemProperty -Path $regPath -Name "PlayerDebugMode" -Value "1" -PropertyType String -Force | Out-Null
    }
    
    # Detect python executable path and avoid WindowsApps alias
    $pyExe = ""
    $pythonCmds = Get-Command "python" -All -ErrorAction SilentlyContinue
    if ($pythonCmds) {
        foreach ($cmd in $pythonCmds) {
            if ($cmd.Source -and ($cmd.Source -notmatch "WindowsApps")) {
                $pyExe = $cmd.Source
                break
            }
        }
    }
    if (-not $pyExe) {
        $searchPaths = @(
            "$env:USERPROFILE\\AppData\\Local\\Programs\\Python\\Python*\\python.exe",
            "$env:USERPROFILE\\AppData\\Local\\Python\\pythoncore*\\python.exe",
            "C:\\Program Files\\Python*\\python.exe",
            "C:\\Program Files (x86)\\Python*\\python.exe",
            "C:\\Python*\\python.exe"
        )
        foreach ($p in $searchPaths) {
            $matched = Resolve-Path $p -ErrorAction SilentlyContinue
            if ($matched) {
                foreach ($m in $matched) {
                    $resolvedPath = $m.Path
                    $file = Get-Item $resolvedPath -ErrorAction SilentlyContinue
                    if ($file -and $file.Length -gt 10kb) {
                        $pyExe = $resolvedPath
                        break
                    }
                }
                if ($pyExe) { break }
            }
        }
    }
    if (-not $pyExe) {
        $pyUrl = "https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe"
        $tempExe = Join-Path $env:TEMP "python-installer.exe"
        
        try {
            [System.Windows.MessageBox]::Show("Para habilitar las funciones de Inteligencia Artificial de Pivot AI Studio, descargaremos e instalaremos Python de forma automática en segundo plano.`n`nEsto puede tardar un minuto de acuerdo a tu conexión a internet. Por favor haz clic en Aceptar para iniciar.", "Instalación de Dependencias", [System.Windows.MessageBoxButton]::OK, [System.Windows.MessageBoxImage]::Information)
            
            $webClient = New-Object System.Net.WebClient
            $webClient.DownloadFile($pyUrl, $tempExe)
            
            $targetPythonDir = Join-Path $env:USERPROFILE "AppData\\Local\\Programs\\Python\\Python311"
            $args = "/quiet InstallAllUsers=0 PrependPath=1 TargetDir=`"$targetPythonDir`""
            
            $installProcess = Start-Process -FilePath $tempExe -ArgumentList $args -Wait -PassThru -WindowStyle Hidden
            
            $pyExe = Join-Path $targetPythonDir "python.exe"
            if (-not (Test-Path $pyExe)) {
                throw "La instalacion silenciosa fallo."
            }
        } catch {
            [System.Windows.MessageBox]::Show("No se detecto una instalacion de Python y fallo la instalacion automatica.`n`nPor favor, descarga e instala Python 3 manualmente (marcando la casilla 'Add Python to PATH') desde python.org e intentalo de nuevo.", "Python Requerido", [System.Windows.MessageBoxButton]::OK, [System.Windows.MessageBoxImage]::Warning)
            throw "Python no encontrado en el sistema."
        } finally {
            if (Test-Path $tempExe) { Remove-Item -Path $tempExe -Force }
        }
    }

    # Run pip install SILENTLY (No terminal window)
    $reqPath = Join-Path $installDir "requirements.txt"
    if (Test-Path $reqPath) {
        $pipArgs = @("-m", "pip", "install", "--user", "--no-warn-script-location", "-r", $reqPath)
        $logOut = Join-Path $installDir "install_log_out.txt"
        $logErr = Join-Path $installDir "install_log_err.txt"
        
        $pipProc = Start-Process -FilePath $pyExe -ArgumentList $pipArgs -WindowStyle Hidden -Wait -PassThru -RedirectStandardOutput $logOut -RedirectStandardError $logErr
        
        if ($pipProc.ExitCode -ne 0) {
            $errText = Get-Content $logErr -Raw -ErrorAction SilentlyContinue
            [System.Windows.MessageBox]::Show("Hubo un problema instalando los componentes de Inteligencia Artificial.`n`nDetalle:`n$errText`n`nPor favor, verifica tu conexión a internet e intenta ejecutar el instalador de nuevo.", "Advertencia de Instalación", [System.Windows.MessageBoxButton]::OK, [System.Windows.MessageBoxImage]::Warning)
            throw "La instalacion de dependencias falló."
        }
    }

    [System.Windows.MessageBox]::Show("¡Pivot AI Studio se ha instalado correctamente!`n`nPor favor, cierra y vuelve a abrir Premiere Pro.", "Instalación Completada", [System.Windows.MessageBoxButton]::OK, [System.Windows.MessageBoxImage]::Information)
} catch {
    [System.Windows.MessageBox]::Show("Error al instalar: " + $_.Exception.Message, "Error de Instalación", [System.Windows.MessageBoxButton]::OK, [System.Windows.MessageBoxImage]::Error)
}
"""
with open(INSTALL_PS1, "w", encoding="utf-8-sig") as f:  # v1.1.0: BOM para que PowerShell 5.1 lea bien las tildes
    f.write(ps1_content)

print("3. Generating build.sed...")
abs_output = os.path.abspath(OUTPUT_EXE)

sed_content = f"""[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=1
HideExtractAnimation=1
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSize=0
RebootMode=N
InstallPrompt=%InstallPrompt%
DisplayLicense=%DisplayLicense%
FinishMessage=%FinishMessage%
TargetName=%TargetName%
FriendlyName=%FriendlyName%
AppLaunched=%AppLaunched%
PostInstallCmd=%PostInstallCmd%
AdminQuietInstCmd=%AdminQuietInstCmd%
UserQuietInstCmd=%UserQuietInstCmd%
SourceFiles=SourceFiles
[Strings]
InstallPrompt=
DisplayLicense=
FinishMessage=
TargetName={abs_output}
FriendlyName=Pivot AI Studio Installer
AppLaunched=cmd /c powershell.exe -ExecutionPolicy Bypass -WindowStyle Hidden -File install.ps1
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
FILE0="payload.zip"
FILE1="install.ps1"
[SourceFiles]
SourceFiles0={SOURCE_DIR}
[SourceFiles0]
%FILE0%=
%FILE1%=
"""
# Use Windows encoding for the .sed file (IExpress does not support UTF-8 well)
with open(BUILD_SED, "w", encoding="mbcs") as f:
    f.write(sed_content)

print("4. Running IExpress (this will also take a minute to package)...")
# Run IExpress silently
result = subprocess.run(["iexpress", "/N", BUILD_SED], capture_output=True, text=True)
if result.returncode != 0:
    print("Error IExpress:", result.stderr)

print("5. Cleaning up...")
if os.path.exists(PAYLOAD_ZIP): os.remove(PAYLOAD_ZIP)
if os.path.exists(INSTALL_PS1): os.remove(INSTALL_PS1)
if os.path.exists(BUILD_SED): os.remove(BUILD_SED)

if os.path.exists(OUTPUT_EXE):
    print("¡Instalador creado correctamente! ->", OUTPUT_EXE)
else:
    print("Hubo un error al crear el instalador.")
