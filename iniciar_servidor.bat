@echo off
chcp 65001 >nul
title Bitacora TI - Servidor
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo  Primero ejecute instalar_servidor.bat
    pause & exit /b 1
)
".venv\Scripts\python.exe" servidor.py %*
pause
