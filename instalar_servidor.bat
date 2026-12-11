@echo off
chcp 65001 >nul
title Bitacora TI - Instalacion del servidor
cd /d "%~dp0"

echo.
echo  === Bitacora TI: instalacion del servidor ===
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo  [ERROR] No se encontro Python. Instale Python 3.10 o superior desde https://www.python.org
    echo          y marque "Add python.exe to PATH" durante la instalacion.
    pause & exit /b 1
)

echo  1/3 Creando entorno virtual...
if not exist ".venv\Scripts\python.exe" python -m venv .venv || (echo  [ERROR] No se pudo crear el entorno & pause & exit /b 1)

echo  2/3 Instalando dependencias (Flask, Waitress, openpyxl)...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt || (echo  [ERROR] Fallo la instalacion de dependencias & pause & exit /b 1)

echo  3/3 Abriendo el puerto 5000 en el Firewall de Windows (requiere administrador)...
net session >nul 2>nul
if errorlevel 1 (
    echo  [Aviso] Sin permisos de administrador: ejecute este archivo como administrador
    echo          o abra el puerto TCP 5000 manualmente para permitir el acceso por red.
) else (
    netsh advfirewall firewall delete rule name="Bitacora TI" >nul 2>nul
    netsh advfirewall firewall add rule name="Bitacora TI" dir=in action=allow protocol=TCP localport=5000 profile=domain,private >nul
    echo         Regla de firewall creada.
)

echo.
echo  Instalacion completa. Ejecute iniciar_servidor.bat para arrancar.
echo.
pause
