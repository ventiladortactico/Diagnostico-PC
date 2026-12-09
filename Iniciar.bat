@echo off
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python no esta instalado o no esta en el PATH.
    echo Instala Python 3.12+ desde https://www.python.org/downloads/
    pause
    exit /b 1
)

python diagnostico.py
if errorlevel 1 (
    echo.
    echo La app se cerro con un error. Copia el mensaje de arriba.
    pause
)
