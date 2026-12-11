# bitacora-ti

Servidor web de **inventario de equipos** y **bitácora de intervenciones** para red interna.
Se alimenta automáticamente con la ficha técnica que genera **SoporteTI** (API con token o
importación de `.json`). Stack libre: Flask + SQLite (+ Waitress y openpyxl).

## Stack

- Python 3.10+; Flask 3.x, Waitress 3.x, openpyxl 3.1+
- SQLite en `datos/bitacora.db` (WAL)
- Frontend HTML/CSS/JS servido por Flask (`templates/`, `static/`)

## Comandos

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt   # Linux/macOS
.venv\Scripts\python.exe -m pip install -r requirements.txt         # Windows
.venv/bin/python servidor.py                 # http://<IP>:5000 (Windows: .venv\Scripts\python.exe)
.venv/bin/python test_app.py                 # suite de pruebas
python -m py_compile app.py servidor.py      # sintaxis sin deps
```

## Estructura

- `app.py` — modelo de datos (SQLite), auth/roles, API de activos/bitácora/panel, importación
  SoporteTI, exportación Excel/CSV, cabeceras de seguridad
- `servidor.py` — arranque en LAN con Waitress (fallback a Flask dev)
- `test_app.py` — pruebas de auth/roles, CRUD, auditoría, importación SoporteTI y exportación
- `templates/`, `static/` — interfaz web
- `*.bat` — instalación, arranque, inicio automático y respaldo (Windows)
- `requirements.txt` — dependencias

## Grafo

```bash
bash /mnt/datos/scripts/grafo.sh .   # construye/actualiza graphify-out/
graphify query "..."                 # consulta (desde la raíz del proyecto)
```

- Vive en `graphify-out/`, un grafo por proyecto. Se actualiza tras cambios de código.
- `graphify-out/` no se commitea: va en `.gitignore`.

## Reglas

- Este proyecto vive en `/mnt/datos/Proyectos/bitacora-ti/`. Nada de copias en `~`, `Descargas` ni `/tmp`.
- **Nunca commitear** `datos/` (base SQLite, `secret.key`, token de API, respaldos) ni `.venv/`.
- Pensado para LAN interna por HTTP. Si se publica fuera de la LAN, usar proxy con HTTPS y
  limitar origen/red; documentar cualquier exposición.
- El token de API se muestra solo a administradores; rotarlo con `POST /api/token` si se filtra.
- Mantener el contrato con SoporteTI: `POST /api/importar` acepta sesión web o `X-API-Token`;
  upsert por `numero_activo` con registro de cambios en la bitácora.

## Estado

- [x] Importar servidor (Flask + SQLite + Waitress) con tests
- [x] Contrato de importación SoporteTI (token y `.json`)
- [ ] Ejecutar `test_app.py` en venv con dependencias y validar flujo real en LAN
- [ ] Endurecer para escenarios fuera de LAN (TLS, rate-limit, CSP) si aplica
