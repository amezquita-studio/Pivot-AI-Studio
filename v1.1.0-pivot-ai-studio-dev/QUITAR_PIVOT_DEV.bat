@echo off
setlocal EnableExtensions
title Quitar Pivot AI Studio DEV
set "EXT_DIR=%APPDATA%\Adobe\CEP\extensions"
set "DEV_NAME=com.pivotai.premieremcp.dev"
set "DEV_LINK=%EXT_DIR%\%DEV_NAME%"
echo.
dir /AL "%EXT_DIR%" 2>nul | findstr /L /I /C:" %DEV_NAME% [" >nul
if errorlevel 1 (
    if exist "%DEV_LINK%" (
        echo  [ERROR] "%DEV_LINK%" no es un enlace. No lo toco.
    ) else (
        echo  El panel DEV no esta instalado.
    )
    goto :fin
)
rem rmdir sobre un enlace solo quita el enlace; tus archivos quedan intactos
rmdir "%DEV_LINK%"
echo  [OK] Panel DEV quitado de Premiere. La carpeta de desarrollo sigue intacta.
:fin
echo.
pause
endlocal
