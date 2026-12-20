@echo off
setlocal
set "ARCHIVO=%~dp0mercadopago_webhook_appsscript.js"
if not exist "%ARCHIVO%" (
  echo No se encontro el archivo:
  echo %ARCHIVO%
  pause
  exit /b 1
)
powershell -NoProfile -Command "Set-Clipboard -Value (Get-Content -LiteralPath '%ARCHIVO%' -Raw -Encoding UTF8)"
echo.
echo Codigo copiado al portapapeles.
echo En Apps Script: borra TODO el contenido de Codigo.gs y pega con Ctrl+V.
echo No tiene que quedar ninguna funcion "myFunction".
echo.
pause
