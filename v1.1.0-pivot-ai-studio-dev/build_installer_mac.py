import os
import zipfile
import shutil

SOURCE_DIR = "."
PAYLOAD_ZIP = "payload_mac.zip"
COMMAND_FILE = "Instalar_PivotAI_Studio_Mac.command"
FINAL_ZIP = "PivotAI_Studio_Mac.zip"

EXCLUDE_DIRS = ['.git', '__pycache__']
EXCLUDE_FILES = [
    PAYLOAD_ZIP, COMMAND_FILE, FINAL_ZIP, 
    "build_installer_mac.py", "build_installer.py", 
    "test.cs", ".env", "config.json", "license.json", "yt_tokens.json",
    "Instalar_PivotAI_Studio.exe", "install.ps1", 
    "build.sed", "payload.zip", "test.zip", "requirements.txt.bak"
]

print("1. Creando payload_mac.zip (esto puede tardar por ffmpeg)...")
with zipfile.ZipFile(PAYLOAD_ZIP, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
    for root, dirs, files in os.walk(SOURCE_DIR):
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
        for f in files:
            if f in EXCLUDE_FILES:
                continue
            file_path = os.path.join(root, f)
            arcname = os.path.relpath(file_path, SOURCE_DIR)
            zf.write(file_path, arcname)

print("2. Generando script de instalacion (.command)...")
bash_script = """#!/bin/bash
clear
echo "========================================================="
echo " Instalando Pivot AI Studio (Mac)"
echo "========================================================="
echo ""

# Get the directory where the .command file resides
DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PAYLOAD_ZIP="$DIR/payload_mac.zip"

if [ ! -f "$PAYLOAD_ZIP" ]; then
    echo "[Error] No se encontro payload_mac.zip en la misma carpeta."
    echo "Por favor, no muevas el archivo .command fuera de su carpeta original."
    read -p "Presiona Enter para salir..."
    exit 1
fi

echo "1. Cerrando Premiere Pro si esta abierto (para evitar conflictos)..."
killall "Adobe Premiere Pro" 2>/dev/null

APP_SUPPORT="$HOME/Library/Application Support"
INSTALL_DIR="$APP_SUPPORT/PivotAIStudio"
CEP_EXTENSIONS="$APP_SUPPORT/Adobe/CEP/extensions"
EXTENSION_DIR="$CEP_EXTENSIONS/com.pivotai.premieremcp"

echo "2. Preparando carpetas de instalacion..."
mkdir -p "$CEP_EXTENSIONS"
rm -rf "$INSTALL_DIR" 2>/dev/null
mkdir -p "$INSTALL_DIR"
rm -rf "$EXTENSION_DIR" 2>/dev/null

echo "3. Extrayendo archivos nativos..."
unzip -q -o "$PAYLOAD_ZIP" -d "$INSTALL_DIR"

echo "4. Creando enlace simbolico para Premiere Pro..."
ln -s "$INSTALL_DIR/premiere-mcp-bridge" "$EXTENSION_DIR"

echo "5. Activando permisos de desarrollador de Adobe (PlayerDebugMode)..."
for i in {10..16}
do
    defaults write com.adobe.CSXS.$i PlayerDebugMode 1
done

echo "6. Instalando dependencias de IA en segundo plano (esto puede tardar unos minutos)..."
if command -v python3 >/dev/null 2>&1; then
    python3 -m pip install --user --no-warn-script-location -r "$INSTALL_DIR/requirements.txt" >/dev/null 2>&1
else
    echo "[ADVERTENCIA] Python3 no esta instalado en este Mac."
    echo "Por favor, instala Python 3 (descargalo de https://www.python.org/) para habilitar las funciones de IA."
fi

echo ""
echo "========================================================="
echo " !Pivot AI Studio se instalo correctamente!"
echo " Ya puedes abrir Adobe Premiere Pro."
echo "========================================================="
echo ""
read -p "Presiona Enter para cerrar esta ventana..."
"""

# Must use newline='\n' so it uses Unix line endings!
with open(COMMAND_FILE, "w", encoding="utf-8", newline='\n') as f:
    f.write(bash_script)

print("3. Empaquetando en el ZIP final con permisos Unix (chmod +x)...")
with zipfile.ZipFile(FINAL_ZIP, 'w', zipfile.ZIP_DEFLATED) as zf:
    # Add payload normally
    zf.write(PAYLOAD_ZIP, PAYLOAD_ZIP)
    
    # Add .command with executable unix permissions
    info = zipfile.ZipInfo(COMMAND_FILE)
    info.external_attr = (0x8000 | 0o755) << 16  # -rwxr-xr-x
    with open(COMMAND_FILE, "rb") as f:
        zf.writestr(info, f.read())

print("4. Limpiando archivos temporales...")
if os.path.exists(PAYLOAD_ZIP):
    os.remove(PAYLOAD_ZIP)
if os.path.exists(COMMAND_FILE):
    os.remove(COMMAND_FILE)

print("!Instalador de Mac creado exitosamente! -> " + FINAL_ZIP)
