"""Bitácora TI — inventario de equipos y bitácora de intervenciones, accesible por red.

Stack libre: Python + Flask + SQLite (+ Waitress como servidor y openpyxl para Excel).
Arranque: python servidor.py   ->   http://<IP_DEL_SERVIDOR>:5000
"""
from __future__ import annotations

import csv
import io
import json
import os
import secrets
import sqlite3
from datetime import datetime
from functools import wraps
from pathlib import Path

from flask import (Flask, Response, g, jsonify, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(os.environ.get("BITACORA_DATA", Path(__file__).resolve().parent / "datos"))
BASE_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = BASE_DIR / "bitacora.db"
KEY_PATH = BASE_DIR / "secret.key"

ESTADOS = ["Activo", "En mantenimiento", "En bodega", "Baja"]
TIPOS = ["Mantenimiento preventivo", "Mantenimiento correctivo", "Incidente", "Actualización",
         "Instalación", "Traslado", "Inventario", "Cambio de datos", "Otro"]

# Campos editables del activo: (columna, etiqueta). El orden define exportaciones y auditoría.
CAMPOS = [
    ("numero_activo", "N° de activo"), ("nombre_equipo", "Nombre de equipo"), ("tipo_equipo", "Tipo"),
    ("area", "Área"), ("ubicacion", "Ubicación"), ("responsable", "Responsable"),
    ("fabricante", "Fabricante"), ("modelo", "Modelo"), ("numero_serie", "N° de serie"),
    ("cpu", "Procesador"), ("ram_gb", "RAM (GB)"), ("almacenamiento", "Almacenamiento"),
    ("so", "Sistema operativo"), ("so_build", "Compilación SO"), ("bios_version", "Versión BIOS"),
    ("bios_fecha", "Fecha BIOS"), ("ip", "Dirección IP"), ("mac", "Dirección MAC"),
    ("estado", "Estado"), ("fecha_adquisicion", "Fecha de adquisición"),
    ("garantia_hasta", "Garantía hasta"), ("notas", "Notas"),
]
COLS = [c for c, _ in CAMPOS]
ETIQUETA = dict(CAMPOS)

SCHEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario TEXT NOT NULL UNIQUE COLLATE NOCASE,
    nombre TEXT NOT NULL,
    clave_hash TEXT NOT NULL,
    rol TEXT NOT NULL DEFAULT 'tecnico',
    activo INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ajustes (clave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS activos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    numero_activo TEXT NOT NULL UNIQUE COLLATE NOCASE,
    nombre_equipo TEXT, tipo_equipo TEXT, area TEXT, ubicacion TEXT, responsable TEXT,
    fabricante TEXT, modelo TEXT, numero_serie TEXT, cpu TEXT, ram_gb REAL, almacenamiento TEXT,
    so TEXT, so_build TEXT, bios_version TEXT, bios_fecha TEXT, ip TEXT, mac TEXT,
    estado TEXT NOT NULL DEFAULT 'Activo', fecha_adquisicion TEXT, garantia_hasta TEXT, notas TEXT,
    ficha_json TEXT,
    creado_en TEXT NOT NULL, actualizado_en TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bitacora (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    activo_id INTEGER NOT NULL REFERENCES activos(id) ON DELETE CASCADE,
    fecha TEXT NOT NULL,
    tipo TEXT NOT NULL,
    descripcion TEXT NOT NULL,
    solucion TEXT,
    tiempo_min INTEGER,
    tecnico TEXT,
    registrado_por TEXT,
    creado_en TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_bit_activo ON bitacora(activo_id, fecha);
CREATE INDEX IF NOT EXISTS ix_act_area ON activos(area);
"""

app = Flask(__name__)
app.json.ensure_ascii = False
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
                  PERMANENT_SESSION_LIFETIME=60 * 60 * 10, MAX_CONTENT_LENGTH=2 * 1024 * 1024)


def _secret_key() -> bytes:
    if not KEY_PATH.exists():
        KEY_PATH.write_bytes(secrets.token_bytes(32))
    return KEY_PATH.read_bytes()


app.secret_key = _secret_key()


# ════════════════════════════════════════════════════════════════════ base de datos
def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect()
    return g.db


@app.teardown_appcontext
def _close(_exc=None):
    con = g.pop("db", None)
    if con is not None:
        con.close()


def init_db() -> None:
    con = connect()
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    if not con.execute("SELECT 1 FROM ajustes WHERE clave='api_token'").fetchone():
        con.execute("INSERT INTO ajustes VALUES ('api_token', ?)", (secrets.token_urlsafe(24),))
    con.commit()
    con.close()


def ajuste(clave: str) -> str | None:
    r = db().execute("SELECT valor FROM ajustes WHERE clave=?", (clave,)).fetchone()
    return r["valor"] if r else None


def hay_usuarios() -> bool:
    return db().execute("SELECT 1 FROM usuarios LIMIT 1").fetchone() is not None


# ════════════════════════════════════════════════════════════════════ respuestas
def ok(data=None, status: int = 200, **extra):
    return jsonify({"ok": True, "data": data, **extra}), status


def fail(msg: str, status: int = 400):
    return jsonify({"ok": False, "error": msg}), status


def body() -> dict:
    d = request.get_json(silent=True)  # exige Content-Type JSON: bloquea formularios de otros sitios
    return d if isinstance(d, dict) else {}


def txt(v, maxlen: int = 500) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return s[:maxlen] if s else None


def fecha_iso(v) -> str | None:
    """Acepta 'YYYY-MM-DD', 'YYYY-MM-DDTHH:MM' o 'YYYY-MM-DD HH:MM[:SS]'."""
    s = txt(v, 25)
    if not s:
        return None
    s = s.replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(s, fmt)
        except ValueError:
            continue
        return dt.strftime("%Y-%m-%d") if fmt == "%Y-%m-%d" else dt.strftime("%Y-%m-%d %H:%M:%S")
    raise ValueError(f"Fecha inválida: {s}")


def limpiar_activo(d: dict, parcial: bool = False) -> dict:
    """Valida y normaliza los campos del activo. Lanza ValueError con un mensaje claro."""
    out = {}
    for c in COLS:
        if c not in d:
            continue
        v = d[c]
        if c == "ram_gb":
            if v in (None, ""):
                out[c] = None
            else:
                try:
                    out[c] = round(float(str(v).replace(",", ".")), 1)
                except ValueError:
                    raise ValueError("RAM (GB) debe ser un número")
        elif c in ("fecha_adquisicion", "garantia_hasta"):
            out[c] = fecha_iso(v)
        elif c == "notas":
            out[c] = txt(v, 4000)
        else:
            out[c] = txt(v)
    if not parcial or "numero_activo" in out:
        if not out.get("numero_activo"):
            raise ValueError("El número de activo es obligatorio")
    if "estado" in out:
        if out["estado"] is None:
            out["estado"] = "Activo"
        elif out["estado"] not in ESTADOS:
            raise ValueError("Estado inválido")
    return out


def map_sysinfo(si: dict) -> dict:
    """Traduce el JSON de SoporteTI (collect_sysinfo) a columnas del activo."""
    def lst(x):
        return x if isinstance(x, list) else ([x] if x else [])

    discos = ", ".join(f"{d.get('Model', '').strip()} ({d.get('GB')} GB)" for d in lst(si.get("Disks")) if d)
    red = [n for n in lst(si.get("Net")) if n and n.get("IP")]
    so = " ".join(x for x in [si.get("OsCaption"), si.get("OsVersion")] if x)
    m = {
        "nombre_equipo": si.get("Name"), "fabricante": si.get("Manufacturer"), "modelo": si.get("Model"),
        "numero_serie": si.get("Serial"), "cpu": si.get("CpuName"), "ram_gb": si.get("RamGB"),
        "almacenamiento": discos or None, "so": so or None, "so_build": si.get("OsBuild"),
        "bios_version": si.get("BiosVersion"), "bios_fecha": si.get("BiosDate"),
        "ip": red[0].get("IP") if red else None, "mac": red[0].get("MAC") if red else None,
    }
    return {k: v for k, v in m.items() if v not in (None, "")}


def registrar(activo_id: int, tipo: str, descripcion: str, **kw) -> int:
    u = session.get("nombre") or kw.pop("por", None) or "Sistema"
    cur = db().execute(
        "INSERT INTO bitacora (activo_id, fecha, tipo, descripcion, solucion, tiempo_min, tecnico,"
        " registrado_por, creado_en) VALUES (?,?,?,?,?,?,?,?,?)",
        (activo_id, kw.get("fecha") or now(), tipo, descripcion, kw.get("solucion"),
         kw.get("tiempo_min"), kw.get("tecnico") or u, u, now()))
    return cur.lastrowid


def diff_texto(antes: dict, despues: dict) -> str:
    """Resume cambios: valores modificados en detalle y campos antes vacíos solo por nombre."""
    norm = lambda x: "" if x is None else str(x)  # noqa: E731
    cambios, completados = [], []
    for c, v in despues.items():
        a = antes.get(c)
        if norm(a) == norm(v):
            continue
        if norm(a) == "":
            completados.append(ETIQUETA.get(c, c))
        else:
            cambios.append(f"{ETIQUETA.get(c, c)}: «{a}» → «{v if norm(v) else '—'}»")
    if completados:
        cambios.append("Se completó: " + ", ".join(completados))
    return "; ".join(cambios)


# ════════════════════════════════════════════════════════════════════ autenticación
def login_required(rol: str | None = None):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if "uid" not in session:
                if request.path.startswith("/api/"):
                    return fail("Sesión expirada. Vuelva a ingresar.", 401)
                return redirect(url_for("login"))
            if rol and session.get("rol") != rol:
                return fail("Requiere rol de administrador", 403)
            return fn(*a, **kw)
        return wrapper
    return deco


@app.route("/login", methods=["GET", "POST"])
def login():
    if not hay_usuarios():
        return redirect(url_for("configurar"))
    error = None
    if request.method == "POST":
        u = db().execute("SELECT * FROM usuarios WHERE usuario=? AND activo=1",
                         (request.form.get("usuario", "").strip(),)).fetchone()
        if u and check_password_hash(u["clave_hash"], request.form.get("clave", "")):
            session.clear()
            session.permanent = True
            session.update(uid=u["id"], nombre=u["nombre"], usuario=u["usuario"], rol=u["rol"])
            return redirect(url_for("index"))
        error = "Usuario o contraseña incorrectos"
    return render_template("login.html", error=error, setup=False)


@app.route("/configurar", methods=["GET", "POST"])
def configurar():
    """Primer arranque: crea el administrador. Se desactiva cuando ya existe un usuario."""
    if hay_usuarios():
        return redirect(url_for("login"))
    error = None
    if request.method == "POST":
        f = request.form
        if len(f.get("clave", "")) < 8:
            error = "La contraseña debe tener al menos 8 caracteres"
        elif f.get("clave") != f.get("clave2"):
            error = "Las contraseñas no coinciden"
        elif not f.get("usuario", "").strip() or not f.get("nombre", "").strip():
            error = "Complete usuario y nombre"
        else:
            db().execute("INSERT INTO usuarios (usuario, nombre, clave_hash, rol, creado_en) VALUES (?,?,?,?,?)",
                         (f["usuario"].strip(), f["nombre"].strip(), generate_password_hash(f["clave"]),
                          "admin", now()))
            db().commit()
            return redirect(url_for("login"))
    return render_template("login.html", error=error, setup=True)


@app.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.get("/")
@login_required()
def index():
    return render_template("index.html", usuario=session["nombre"], rol=session["rol"],
                           estados=ESTADOS, tipos=TIPOS)


@app.get("/api/me")
@login_required()
def me():
    return ok({"nombre": session["nombre"], "usuario": session["usuario"], "rol": session["rol"],
               "estados": ESTADOS, "tipos": TIPOS, "campos": CAMPOS})


# ════════════════════════════════════════════════════════════════════ activos
def _filtros_activos():
    q, where, params = request.args.get("q", "").strip(), [], []
    if q:
        where.append("(numero_activo LIKE ? OR nombre_equipo LIKE ? OR responsable LIKE ? OR modelo LIKE ?"
                     " OR numero_serie LIKE ? OR ubicacion LIKE ? OR ip LIKE ?)")
        params += [f"%{q}%"] * 7
    for campo in ("area", "estado", "tipo_equipo"):
        v = request.args.get(campo, "").strip()
        if v:
            where.append(f"{campo} = ?")
            params.append(v)
    return ("WHERE " + " AND ".join(where)) if where else "", params


@app.get("/api/activos")
@login_required()
def activos_listar():
    clause, params = _filtros_activos()
    try:
        page = max(1, int(request.args.get("page", 1)))
        per = min(200, max(5, int(request.args.get("per", 25))))
    except ValueError:
        return fail("Paginación inválida")
    orden = request.args.get("orden", "numero_activo")
    if orden not in COLS + ["actualizado_en"]:
        orden = "numero_activo"
    total = db().execute(f"SELECT COUNT(*) FROM activos {clause}", params).fetchone()[0]
    rows = db().execute(
        f"SELECT a.*, (SELECT MAX(fecha) FROM bitacora b WHERE b.activo_id=a.id) AS ultimo_evento"
        f" FROM activos a {clause} ORDER BY {orden} COLLATE NOCASE LIMIT ? OFFSET ?",
        params + [per, (page - 1) * per]).fetchall()
    data = [{k: r[k] for k in r.keys() if k != "ficha_json"} for r in rows]
    return ok(data, total=total, page=page, per=per)


@app.get("/api/activos/<int:aid>")
@login_required()
def activos_ver(aid):
    r = db().execute("SELECT * FROM activos WHERE id=?", (aid,)).fetchone()
    if not r:
        return fail("Activo no encontrado", 404)
    d = dict(r)
    d["ficha"] = json.loads(d.pop("ficha_json") or "null")
    return ok(d)


@app.post("/api/activos")
@login_required()
def activos_crear():
    d = body()
    try:
        a = limpiar_activo(d)
    except ValueError as e:
        return fail(str(e))
    if db().execute("SELECT 1 FROM activos WHERE numero_activo=?", (a["numero_activo"],)).fetchone():
        return fail(f"Ya existe el activo {a['numero_activo']}", 409)
    a.setdefault("estado", "Activo")
    ficha = d.get("ficha")
    a["ficha_json"] = json.dumps(ficha, ensure_ascii=False) if isinstance(ficha, dict) else None
    a["creado_en"] = a["actualizado_en"] = now()
    cur = db().execute(f"INSERT INTO activos ({', '.join(a)}) VALUES ({', '.join('?' * len(a))})",
                       list(a.values()))
    registrar(cur.lastrowid, "Inventario", "Alta del equipo en el inventario"
              + (" (ficha técnica de SoporteTI)" if ficha else ""))
    db().commit()
    return ok({"id": cur.lastrowid}, 201)


@app.put("/api/activos/<int:aid>")
@login_required()
def activos_editar(aid):
    antes = db().execute("SELECT * FROM activos WHERE id=?", (aid,)).fetchone()
    if not antes:
        return fail("Activo no encontrado", 404)
    d = body()
    try:
        a = limpiar_activo(d, parcial=True)
    except ValueError as e:
        return fail(str(e))
    if "numero_activo" in a and db().execute("SELECT 1 FROM activos WHERE numero_activo=? AND id<>?",
                                             (a["numero_activo"], aid)).fetchone():
        return fail(f"Ya existe el activo {a['numero_activo']}", 409)
    if isinstance(d.get("ficha"), dict):
        a["ficha_json"] = json.dumps(d["ficha"], ensure_ascii=False)
    cambios = diff_texto(dict(antes), {k: v for k, v in a.items() if k != "ficha_json"})
    if not cambios and "ficha_json" not in a:
        return ok({"id": aid, "cambios": ""})
    a["actualizado_en"] = now()
    db().execute(f"UPDATE activos SET {', '.join(f'{k}=?' for k in a)} WHERE id=?", [*a.values(), aid])
    if cambios:
        movido = any(k in a and (a[k] or "") != (antes[k] or "") for k in ("area", "ubicacion"))
        tipo = "Traslado" if movido else "Cambio de datos"
        registrar(aid, tipo, cambios)
    db().commit()
    return ok({"id": aid, "cambios": cambios})


@app.delete("/api/activos/<int:aid>")
@login_required("admin")
def activos_borrar(aid):
    db().execute("DELETE FROM activos WHERE id=?", (aid,))
    db().commit()
    return ok()


@app.get("/api/sugerencias")
@login_required()
def sugerencias():
    """Valores ya usados para autocompletar (como los combos de GLPI)."""
    out = {}
    for c in ("area", "ubicacion", "responsable", "tipo_equipo", "fabricante"):
        out[c] = [r[0] for r in db().execute(
            f"SELECT DISTINCT {c} FROM activos WHERE {c} IS NOT NULL AND {c}<>'' ORDER BY {c} COLLATE NOCASE")]
    out["tecnico"] = [r[0] for r in db().execute(
        "SELECT nombre FROM usuarios WHERE activo=1 UNION SELECT DISTINCT tecnico FROM bitacora"
        " WHERE tecnico IS NOT NULL ORDER BY 1")]
    return ok(out)


# ════════════════════════════════════════════════════════════════════ bitácora
def _evento(d: dict) -> dict:
    desc = txt(d.get("descripcion"), 4000)
    if not desc:
        raise ValueError("La descripción es obligatoria")
    tipo = d.get("tipo") or "Otro"
    if tipo not in TIPOS:
        raise ValueError("Tipo de evento inválido")
    tm = d.get("tiempo_min")
    try:
        tm = int(tm) if tm not in (None, "") else None
    except ValueError:
        raise ValueError("El tiempo debe ser un número entero de minutos")
    if tm is not None and not 0 <= tm <= 100000:
        raise ValueError("Tiempo fuera de rango")
    return {"fecha": fecha_iso(d.get("fecha")), "tipo": tipo, "descripcion": desc,
            "solucion": txt(d.get("solucion"), 4000), "tiempo_min": tm, "tecnico": txt(d.get("tecnico"), 120)}


@app.get("/api/activos/<int:aid>/bitacora")
@login_required()
def bitacora_activo(aid):
    rows = db().execute("SELECT * FROM bitacora WHERE activo_id=? ORDER BY fecha DESC, id DESC", (aid,))
    return ok([dict(r) for r in rows])


@app.post("/api/activos/<int:aid>/bitacora")
@login_required()
def bitacora_crear(aid):
    if not db().execute("SELECT 1 FROM activos WHERE id=?", (aid,)).fetchone():
        return fail("Activo no encontrado", 404)
    d = body()
    try:
        e = _evento(d)
    except ValueError as ex:
        return fail(str(ex))
    bid = registrar(aid, e.pop("tipo"), e.pop("descripcion"), **e)
    if d.get("nuevo_estado") in ESTADOS:
        db().execute("UPDATE activos SET estado=?, actualizado_en=? WHERE id=?", (d["nuevo_estado"], now(), aid))
    db().commit()
    return ok({"id": bid}, 201)


@app.delete("/api/bitacora/<int:bid>")
@login_required("admin")
def bitacora_borrar(bid):
    db().execute("DELETE FROM bitacora WHERE id=?", (bid,))
    db().commit()
    return ok()


def _filtros_bitacora():
    where, params = [], []
    for arg, sql in (("desde", "b.fecha >= ?"), ("hasta", "b.fecha <= ?")):
        v = request.args.get(arg, "").strip()
        if v:
            where.append(sql)
            params.append(v + (" 23:59:59" if arg == "hasta" and len(v) == 10 else ""))
    for arg, col in (("tipo", "b.tipo"), ("tecnico", "b.tecnico"), ("area", "a.area")):
        v = request.args.get(arg, "").strip()
        if v:
            where.append(f"{col} = ?")
            params.append(v)
    q = request.args.get("q", "").strip()
    if q:
        where.append("(b.descripcion LIKE ? OR b.solucion LIKE ? OR a.numero_activo LIKE ? OR a.nombre_equipo LIKE ?)")
        params += [f"%{q}%"] * 4
    return ("WHERE " + " AND ".join(where)) if where else "", params


_BIT_SQL = ("SELECT b.*, a.numero_activo, a.nombre_equipo, a.area, a.ubicacion FROM bitacora b"
            " JOIN activos a ON a.id=b.activo_id {w} ORDER BY b.fecha DESC, b.id DESC")


@app.get("/api/bitacora")
@login_required()
def bitacora_global():
    w, p = _filtros_bitacora()
    lim = min(1000, max(10, request.args.get("limite", 300, type=int)))
    rows = db().execute(_BIT_SQL.format(w=w) + " LIMIT ?", p + [lim]).fetchall()
    return ok([dict(r) for r in rows])


# ════════════════════════════════════════════════════════════════════ panel
@app.get("/api/panel")
@login_required()
def panel():
    c = db()
    est = {r[0]: r[1] for r in c.execute("SELECT estado, COUNT(*) FROM activos GROUP BY estado")}
    mes = datetime.now().strftime("%Y-%m-01")
    return ok({
        "total": sum(est.values()), "por_estado": est,
        "eventos_mes": c.execute("SELECT COUNT(*) FROM bitacora WHERE fecha >= ?", (mes,)).fetchone()[0],
        "minutos_mes": c.execute("SELECT COALESCE(SUM(tiempo_min),0) FROM bitacora WHERE fecha >= ?",
                                 (mes,)).fetchone()[0],
        "por_area": [dict(r) for r in c.execute(
            "SELECT COALESCE(NULLIF(area,''),'Sin área') AS area, COUNT(*) AS n FROM activos"
            " GROUP BY 1 ORDER BY n DESC LIMIT 10")],
        "por_tipo": [dict(r) for r in c.execute(
            "SELECT tipo, COUNT(*) AS n FROM bitacora WHERE fecha >= date('now','-90 day') GROUP BY tipo ORDER BY n DESC")],
        "sin_revision": [dict(r) for r in c.execute(
            "SELECT a.id, a.numero_activo, a.nombre_equipo, a.area, MAX(b.fecha) AS ultimo FROM activos a"
            " LEFT JOIN bitacora b ON b.activo_id=a.id AND b.tipo LIKE 'Mantenimiento%'"
            " WHERE a.estado<>'Baja' GROUP BY a.id"
            " HAVING ultimo IS NULL OR ultimo < date('now','-180 day') ORDER BY ultimo LIMIT 8")],
        "garantias": [dict(r) for r in c.execute(
            "SELECT id, numero_activo, nombre_equipo, garantia_hasta FROM activos WHERE estado<>'Baja'"
            " AND garantia_hasta BETWEEN date('now') AND date('now','+90 day') ORDER BY garantia_hasta LIMIT 8")],
        "recientes": [dict(r) for r in c.execute(_BIT_SQL.format(w="") + " LIMIT 8")],
    })


# ════════════════════════════════════════════════════════════════════ SoporteTI
@app.post("/api/importar")
def importar():
    """Alta/actualización desde SoporteTI. Acepta sesión web o encabezado X-API-Token."""
    token = request.headers.get("X-API-Token", "")
    por_api = bool(token) and secrets.compare_digest(token, ajuste("api_token") or "")
    if not por_api and "uid" not in session:
        return fail("No autorizado: token inválido o sesión no iniciada", 401)
    d = body()
    si = d.get("ficha") if isinstance(d.get("ficha"), dict) else None
    if not si:
        return fail("Falta la ficha técnica (campo 'ficha')")
    manual = {k: d[k] for k in ("numero_activo", "area", "ubicacion", "responsable", "tipo_equipo")
              if txt(d.get(k))}
    datos = {**map_sysinfo(si), **manual}
    try:
        datos = limpiar_activo(datos)
    except ValueError as e:
        return fail(str(e))
    por = txt(d.get("tecnico"), 120) or "SoporteTI"
    fj = json.dumps(si, ensure_ascii=False)
    actual = db().execute("SELECT * FROM activos WHERE numero_activo=?", (datos["numero_activo"],)).fetchone()
    if actual:
        cambios = diff_texto(dict(actual), datos)
        datos.update(ficha_json=fj, actualizado_en=now())
        db().execute(f"UPDATE activos SET {', '.join(f'{k}=?' for k in datos)} WHERE id=?",
                     [*datos.values(), actual["id"]])
        aid, accion = actual["id"], "actualizado"
        registrar(aid, "Inventario", "Inventario desde SoporteTI" + (f". Cambios: {cambios}" if cambios else
                                                                      ": sin cambios"), tecnico=por, por=por)
    else:
        datos.update(ficha_json=fj, estado="Activo", creado_en=now(), actualizado_en=now())
        cur = db().execute(f"INSERT INTO activos ({', '.join(datos)}) VALUES ({', '.join('?' * len(datos))})",
                           list(datos.values()))
        aid, accion = cur.lastrowid, "creado"
        registrar(aid, "Inventario", "Alta del equipo desde SoporteTI", tecnico=por, por=por)
    nota = txt(d.get("nota"), 4000)
    if nota:
        registrar(aid, "Otro", nota, tecnico=por, por=por)
    db().commit()
    return ok({"id": aid, "accion": accion, "numero_activo": datos["numero_activo"]})


@app.post("/api/mapear_ficha")
@login_required()
def mapear_ficha():
    """Convierte una ficha de SoporteTI en campos del formulario (sin guardar)."""
    d = body()
    si = d.get("ficha") if isinstance(d.get("ficha"), dict) else d
    if not si.get("Name") and not si.get("Serial"):
        return fail("El archivo no parece una ficha de SoporteTI")
    campos = map_sysinfo(si)
    for k in ("numero_activo", "area", "ubicacion", "responsable", "tipo_equipo"):
        if txt(d.get(k)):
            campos[k] = d[k]
    return ok({"campos": campos, "ficha": si})


# ════════════════════════════════════════════════════════════════════ exportar
def _tabla(nombre: str, encabezados: list[str], filas: list[list]):
    fecha = datetime.now().strftime("%Y%m%d_%H%M")
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";")
        w.writerow(encabezados)
        w.writerows(filas)
        return Response("﻿" + buf.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename={nombre}_{fecha}.csv"})
    wb = Workbook()
    ws = wb.active
    ws.title = nombre[:30]
    ws.append(encabezados)
    for f in filas:
        ws.append(f)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF", name="Arial")
        cell.fill = PatternFill("solid", fgColor="0B1F3A")
        cell.alignment = Alignment(vertical="center")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for i, h in enumerate(encabezados, 1):
        largo = max([len(str(h))] + [len(str(f[i - 1] or "")) for f in filas[:500]])
        ws.column_dimensions[get_column_letter(i)].width = min(60, max(10, largo + 2))
    buf = io.BytesIO()
    wb.save(buf)
    return Response(buf.getvalue(),
                    mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename={nombre}_{fecha}.xlsx"})


@app.get("/exportar/activos")
@login_required()
def exportar_activos():
    clause, params = _filtros_activos()
    rows = db().execute(f"SELECT * FROM activos {clause} ORDER BY numero_activo", params).fetchall()
    return _tabla("Inventario", [e for _, e in CAMPOS] + ["Actualizado"],
                  [[r[c] for c in COLS] + [r["actualizado_en"]] for r in rows])


@app.get("/exportar/bitacora")
@login_required()
def exportar_bitacora():
    w, p = _filtros_bitacora()
    rows = db().execute(_BIT_SQL.format(w=w), p).fetchall()
    cols = ["fecha", "numero_activo", "nombre_equipo", "area", "ubicacion", "tipo", "descripcion",
            "solucion", "tiempo_min", "tecnico", "registrado_por"]
    enc = ["Fecha", "N° activo", "Equipo", "Área", "Ubicación", "Tipo", "Descripción", "Solución",
           "Minutos", "Técnico", "Registrado por"]
    return _tabla("Bitacora", enc, [[r[c] for c in cols] for r in rows])


# ════════════════════════════════════════════════════════════════════ usuarios / ajustes
@app.get("/api/usuarios")
@login_required("admin")
def usuarios_listar():
    rows = db().execute("SELECT id, usuario, nombre, rol, activo, creado_en FROM usuarios ORDER BY nombre")
    return ok([dict(r) for r in rows], api_token=ajuste("api_token"))


@app.post("/api/usuarios")
@login_required("admin")
def usuarios_crear():
    d = body()
    usuario, nombre, clave = txt(d.get("usuario"), 60), txt(d.get("nombre"), 120), d.get("clave") or ""
    rol = d.get("rol") if d.get("rol") in ("admin", "tecnico") else "tecnico"
    if not usuario or not nombre:
        return fail("Usuario y nombre son obligatorios")
    if len(clave) < 8:
        return fail("La contraseña debe tener al menos 8 caracteres")
    try:
        db().execute("INSERT INTO usuarios (usuario, nombre, clave_hash, rol, creado_en) VALUES (?,?,?,?,?)",
                     (usuario, nombre, generate_password_hash(clave), rol, now()))
    except sqlite3.IntegrityError:
        return fail("Ese usuario ya existe", 409)
    db().commit()
    return ok(None, 201)


@app.put("/api/usuarios/<int:uid>")
@login_required("admin")
def usuarios_editar(uid):
    d, sets, vals = body(), [], []
    if "activo" in d:
        if uid == session["uid"] and not d["activo"]:
            return fail("No puede desactivar su propio usuario")
        sets.append("activo=?")
        vals.append(1 if d["activo"] else 0)
    if d.get("rol") in ("admin", "tecnico"):
        if uid == session["uid"] and d["rol"] != "admin":
            return fail("No puede quitarse el rol de administrador")
        sets.append("rol=?")
        vals.append(d["rol"])
    if d.get("clave"):
        if len(d["clave"]) < 8:
            return fail("La contraseña debe tener al menos 8 caracteres")
        sets.append("clave_hash=?")
        vals.append(generate_password_hash(d["clave"]))
    if not sets:
        return fail("Nada que actualizar")
    db().execute(f"UPDATE usuarios SET {', '.join(sets)} WHERE id=?", [*vals, uid])
    db().commit()
    return ok()


@app.put("/api/mi_clave")
@login_required()
def mi_clave():
    d = body()
    u = db().execute("SELECT clave_hash FROM usuarios WHERE id=?", (session["uid"],)).fetchone()
    if not u or not check_password_hash(u["clave_hash"], d.get("actual", "")):
        return fail("La contraseña actual no es correcta")
    if len(d.get("nueva", "")) < 8:
        return fail("La nueva contraseña debe tener al menos 8 caracteres")
    db().execute("UPDATE usuarios SET clave_hash=? WHERE id=?", (generate_password_hash(d["nueva"]), session["uid"]))
    db().commit()
    return ok()


@app.post("/api/token")
@login_required("admin")
def token_regenerar():
    t = secrets.token_urlsafe(24)
    db().execute("UPDATE ajustes SET valor=? WHERE clave='api_token'", (t,))
    db().commit()
    return ok(t)


@app.after_request
def _cabeceras(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


init_db()
