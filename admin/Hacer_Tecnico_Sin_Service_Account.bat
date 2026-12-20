@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ============================================
echo  Activar tecnico de PRUEBA (sin service account)
echo ============================================
echo.
echo Usa la sesion de Firebase CLI de esta PC.
echo Solo para pruebas. Para clientes reales usa Hacer_Tecnico.bat.
echo.

where node >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js no esta instalado o no esta en el PATH.
    pause
    exit /b 1
)

set "EMAIL="
set /p "EMAIL=Email del tecnico de prueba: "
if "%EMAIL%"=="" (
    echo No ingresaste un email.
    pause
    exit /b 1
)

set "DIAS=365"
set "DIAS_IN="
set /p "DIAS_IN=Dias de prueba [365]: "
if not "%DIAS_IN%"=="" set "DIAS=%DIAS_IN%"

echo.
node "herramientas\activar_tecnico_cli.js" "%EMAIL%" %DIAS%
echo.
pause
