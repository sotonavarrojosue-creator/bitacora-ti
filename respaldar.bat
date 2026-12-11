@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Copia consistente de la base aunque el servidor esté en uso (API de respaldo de SQLite).
".venv\Scripts\python.exe" -c "import sqlite3,datetime,pathlib;d=pathlib.Path('datos/respaldos');d.mkdir(exist_ok=True);f=d/('bitacora_'+datetime.datetime.now().strftime('%%Y%%m%%d_%%H%%M')+'.db');s=sqlite3.connect('datos/bitacora.db');t=sqlite3.connect(f);s.backup(t);t.close();s.close();print('Respaldo creado:',f)"
pause
