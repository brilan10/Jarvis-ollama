@echo off
title Iniciar Dashboard Impresora 3D
cd /d "%~dp0"

echo ===================================================
echo   INICIANDO TELEMETRIA DE IMPRESORA 3D (JARVIS CORE)
echo ===================================================
echo.

if exist ".venv\Scripts\pythonw.exe" (
    echo [INFO] Iniciando monitor en entorno virtual (.venv)...
    start "" ".venv\Scripts\pythonw.exe" orca_monitor.py
) else (
    echo [INFO] Iniciando monitor en entorno global (Python)...
    start "" pythonw.exe orca_monitor.py
)

echo [OK] Servidor web iniciado en http://localhost:7126
echo [OK] Monitor de procesos de OrcaSlicer iniciado en segundo plano.
echo.
echo El panel se abrira de manera automatica en tu navegador al iniciar OrcaSlicer.
echo.
timeout /t 3
