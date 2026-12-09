@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ============================================
echo  Activar tecnico (con service account)
echo ============================================
echo.

if not exist "service-account.json" (
    echo Falta el archivo service-account.json en esta carpeta.
    echo.
    echo 1. Se va a abrir la pagina de Firebase.
    echo 2. Proyecto opticheck-934d0 - Configuracion del proyecto.
    echo 3. Pestana "Cuentas de servicio".
    echo 4. "Generar nueva clave privada".
    echo 5. Guarda el JSON como:
    echo    %cd%\service-account.json
    echo.
    start "" "https://console.firebase.google.com/project/opticheck-934d0/settings/serviceaccounts/adminsdk"
    pause
    exit /b 1
)

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python no esta instalado o no esta en el PATH.
    pause
    exit /b 1
)

set "FIREBASE_SERVICE_ACCOUNT=%cd%\service-account.json"

set "EMAIL="
set /p "EMAIL=Email del tecnico a activar: "
if "%EMAIL%"=="" (
    echo No ingresaste un email.
    pause
    exit /b 1
)

set "DIAS=365"
set "DIAS_IN="
set /p "DIAS_IN=Dias de prueba [365]: "
if not "%DIAS_IN%"=="" set "DIAS=%DIAS_IN%"

set "VERIF=n"
set "VERIF_IN="
set /p "VERIF_IN=Marcar email como verificado? (s/n) [n]: "
if /i "%VERIF_IN%"=="s" set "VERIF=s"

set "VERIF_ARG="
if /i "%VERIF%"=="s" set "VERIF_ARG=--verificar"

echo.
python activar_licencia.py "%EMAIL%" %DIAS% %VERIF_ARG%
echo.
pause
