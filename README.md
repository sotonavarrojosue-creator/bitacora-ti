# Bitácora TI

Inventario de equipos y bitácora de intervenciones, accesible desde cualquier PC de la red con un navegador.
Se alimenta automáticamente con la ficha técnica que genera **SoporteTI portable**.

Todo es software libre y sin licencias: Python (PSF), Flask (BSD), Waitress (ZPL), openpyxl (MIT), SQLite (dominio público).

## Referencias tomadas

| Programa | Qué se tomó |
|---|---|
| Snipe-IT | Ficha por N° de activo, historial automático de cambios, estados del equipo |
| GLPI | Campos con autocompletado (área, ubicación, responsable), bitácora global filtrable |
| OCS Inventory / agente GLPI | Inventario enviado desde el equipo (aquí: SoporteTI) con token, actualización si ya existe |

## Instalación del servidor (una sola vez)

Requisito: un equipo Windows que quede encendido, con **Python 3.10+** ("Add python.exe to PATH" marcado).

1. Copie la carpeta `bitacora_ti` al servidor (ej. `C:\BitacoraTI`).
2. Clic derecho en `instalar_servidor.bat` → **Ejecutar como administrador** (crea el entorno, instala dependencias y abre el puerto 5000 en el firewall).
3. Ejecute `iniciar_servidor.bat`. La ventana muestra la dirección de acceso, por ejemplo `http://10.20.30.5:5000`.
4. (Opcional) `inicio_automatico.bat` como administrador: el servidor arranca solo con Windows, sin ventana.

## Primer uso

1. Abra la dirección en el navegador. La primera vez pide crear el **administrador**.
2. En **Usuarios**, cree una cuenta por técnico (rol *Técnico* o *Administrador*).
3. Registre equipos en **Equipos → + Nuevo equipo**, o impórtelos desde SoporteTI.

## Conectar SoporteTI

- **Directo por red:** en SoporteTI → pestaña *Equipo* → **Enviar a Bitácora TI**. Indique servidor, token (lo ve el administrador en *Conectar SoporteTI*) y N° de activo, área y ubicación. SoporteTI guarda servidor y token en `bitacora_ti.json` junto al ejecutable.
- **Sin red:** SoporteTI → **Exportar ficha (.json)** → en la web, *Equipos → Importar ficha SoporteTI*.

Si el N° de activo ya existe, se actualiza la ficha y queda un registro de *Inventario* con los cambios detectados.

## Funciones

- Panel: totales por estado, horas técnicas del mes, equipos por área, equipos sin mantenimiento en 6 meses, garantías por vencer.
- Equipos: búsqueda por activo, nombre, serie, IP o responsable; filtros; exportación a Excel.
- Ficha del equipo: datos administrativos, técnicos y detalle completo de SoporteTI (RAM por módulo, GPU, discos, red, Secure Boot…), bitácora en línea de tiempo, impresión.
- Bitácora: registros con tipo, falla, solución, técnico y minutos; cambio de estado del equipo; filtros por fecha, tipo, técnico y área; exportación a Excel.
- Auditoría automática: cada edición queda registrada (cambio de área/ubicación = *Traslado*).
- Seguridad: usuarios con contraseña cifrada, roles, token para SoporteTI, solo el administrador elimina.

## Datos y respaldo

Toda la información está en `datos\bitacora.db`. Ejecute `respaldar.bat` (puede hacerse con el servidor en uso) y guarde la copia de `datos\respaldos\` en otro equipo.
Para usar otra carpeta de datos, defina la variable de entorno `BITACORA_DATA`.

## Pruebas

```
.venv\Scripts\python.exe test_app.py
```

## Notas

- Uso pensado para la red interna (HTTP). Si se publica fuera de la LAN, colóquelo detrás de un proxy con HTTPS.
- Puerto distinto: `iniciar_servidor.bat --puerto 8080` (y ajuste la regla del firewall).
