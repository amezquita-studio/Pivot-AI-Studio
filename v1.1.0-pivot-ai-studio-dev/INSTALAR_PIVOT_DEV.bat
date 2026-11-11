@echo off
setlocal EnableExtensions
title Instalar Pivot AI Studio DEV

rem ==============================================================
rem  Pivot AI Studio DEV - instalador de desarrollo (doble clic)
rem  1) Repara el Pivot normal si su enlace apunta a una carpeta que ya no existe
rem  2) Enlaza este panel DEV en las extensiones de Adobe
rem  No copia ni borra archivos de tus proyectos.
rem ==============================================================

set "DEV_SRC=%~dp0premiere-mcp-bridge"
set "NORMAL_SRC=%~dp0..\v1.0.0-pivot-ai-studio\premiere-mcp-bridge"
set "EXT_DIR=%APPDATA%\Adobe\CEP\extensions"
set "DEV_NAME=com.pivotai.premieremcp.dev"
set "NORMAL_NAME=com.pivotai.premieremcp"
set "DEV_LINK=%EXT_DIR%\%DEV_NAME%"
set "NORMAL_LINK=%EXT_DIR%\%NORMAL_NAME%"

echo.
echo  === Pivot AI Studio DEV ===
echo.

if not exist "%DEV_SRC%\CSXS\manifest.xml" (
    echo  [ERROR] No encuentro "%DEV_SRC%\CSXS\manifest.xml".
    echo  Ejecuta este archivo desde la carpeta v1.1.0-pivot-ai-studio-dev.
    goto :fin
)
if not exist "%EXT_DIR%" mkdir "%EXT_DIR%"

rem ---------- 1) Pivot normal ----------
call :limpiar_roto "pivot-ai"
call :limpiar_roto "%NORMAL_NAME%"
if exist "%NORMAL_LINK%\CSXS\manifest.xml" (
    echo  [OK] Pivot AI Studio normal ya esta instalado.
) else (
    if exist "%NORMAL_SRC%\CSXS\manifest.xml" (
        mklink /J "%NORMAL_LINK%" "%NORMAL_SRC%" >nul
        if errorlevel 1 (
            echo  [ERROR] No se pudo enlazar el Pivot normal.
        ) else (
            echo  [OK] Pivot AI Studio normal enlazado a v1.0.0-pivot-ai-studio.
        )
    ) else (
        echo  [AVISO] No encuentro la carpeta v1.0.0-pivot-ai-studio junto a esta carpeta.
    )
)

rem ---------- 2) Pivot DEV ----------
call :limpiar_roto "%DEV_NAME%"
if exist "%DEV_LINK%" (
    call :es_enlace "%DEV_NAME%"
    if errorlevel 1 (
        echo  [ERROR] "%DEV_LINK%" es una carpeta real, no un enlace. No la toco.
        echo  Renombrala o muevela y vuelve a ejecutar este archivo.
        goto :fin
    )
    rmdir "%DEV_LINK%"
)
mklink /J "%DEV_LINK%" "%DEV_SRC%" >nul
if errorlevel 1 (
    echo  [ERROR] No se pudo crear el enlace en "%DEV_LINK%".
    goto :fin
)
echo  [OK] Pivot AI Studio DEV enlazado.

rem Permitir extensiones sin firmar (necesario para paneles en desarrollo)
for /L %%i in (9,1,16) do reg add "HKCU\Software\Adobe\CSXS.%%i" /v PlayerDebugMode /t REG_SZ /d 1 /f >nul 2>&1
echo  [OK] Modo depuracion de CEP activado (CSXS 9 a 16).

echo.
echo  Extensiones enlazadas ahora:
echo  --------------------------------------------------------------
dir /AL "%EXT_DIR%" | findstr /L /C:"["
echo  --------------------------------------------------------------
echo.
echo  Listo. Cierra Premiere Pro por completo y vuelvelo a abrir.
echo  Luego: Ventana ^> Extensiones ^> Pivot AI Studio  y  Pivot AI Studio DEV
goto :fin

rem ---------- subrutinas ----------
:es_enlace
rem errorlevel 0 si %1 es un enlace (junction) dentro de EXT_DIR
dir /AL "%EXT_DIR%" 2>nul | findstr /L /I /C:" %~1 [" >nul
exit /b %errorlevel%

:limpiar_roto
rem Quita un enlace SOLO si es enlace y su destino ya no existe (rmdir no borra el destino)
rem (un enlace roto puede no responder a "if exist"; se mira en el listado de enlaces)
call :es_enlace "%~1"
if errorlevel 1 exit /b 0
if exist "%EXT_DIR%\%~1\CSXS\manifest.xml" exit /b 0
rmdir "%EXT_DIR%\%~1"
echo  [OK] Quitado enlace roto: %~1
exit /b 0

:fin
echo.
pause
endlocal
