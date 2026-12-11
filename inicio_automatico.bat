@echo off
chcp 65001 >nul
title Bitacora TI - Inicio automatico
cd /d "%~dp0"
net session >nul 2>nul
if errorlevel 1 (echo  Ejecute este archivo como administrador. & pause & exit /b 1)

echo  Creando tarea programada "Bitacora TI" (arranca con Windows, sin iniciar sesion)...
schtasks /Create /F /TN "Bitacora TI" /SC ONSTART /RU SYSTEM /RL HIGHEST ^
  /TR "\"%~dp0.venv\Scripts\pythonw.exe\" \"%~dp0servidor.py\"" || (pause & exit /b 1)
schtasks /Run /TN "Bitacora TI" >nul
echo  Listo. El servidor queda corriendo en segundo plano y arrancara en cada reinicio.
echo  Para quitarlo:  schtasks /Delete /TN "Bitacora TI" /F
pause
