"""Pruebas de Bitácora TI. Ejecutar: python test_app.py"""
import os
import tempfile
import unittest

os.environ["BITACORA_DATA"] = tempfile.mkdtemp()
import app as A  # noqa: E402

FICHA = {"Name": "PC-ADM-01", "Manufacturer": "Dell Inc.", "Model": "OptiPlex 7090", "Serial": "ABC123",
         "BiosVersion": "1.22.0", "BiosDate": "2024-03-01", "OsCaption": "Microsoft Windows 11 Pro",
         "OsVersion": "23H2", "OsBuild": "22631.4460", "CpuName": "Intel Core i5-10505", "RamGB": 15.8,
         "Disks": [{"Model": "NVMe KIOXIA", "GB": 477}], "Net": [{"Desc": "Intel I219", "IP": "10.1.2.3", "MAC": "AA-BB"}]}


class Base(unittest.TestCase):
    def setUp(self):
        A.DB_PATH.unlink(missing_ok=True)
        A.init_db()
        self.c = A.app.test_client()
        self.c.post("/configurar", data={"nombre": "Admin", "usuario": "admin", "clave": "secreta123", "clave2": "secreta123"})
        self.c.post("/login", data={"usuario": "admin", "clave": "secreta123"})

    def j(self, r, code=200):
        self.assertEqual(r.status_code, code, r.get_data(as_text=True))
        return r.get_json()


class TestAuth(Base):
    def test_sin_sesion_bloquea_api(self):
        c = A.app.test_client()
        self.assertEqual(c.get("/api/activos").status_code, 401)
        self.assertEqual(c.get("/").status_code, 302)

    def test_configurar_solo_una_vez(self):
        r = A.app.test_client().post("/configurar", data={"nombre": "X", "usuario": "x", "clave": "12345678", "clave2": "12345678"})
        self.assertEqual(r.status_code, 302)
        with A.app.app_context():
            self.assertEqual(A.db().execute("SELECT COUNT(*) FROM usuarios").fetchone()[0], 1)

    def test_login_incorrecto(self):
        r = A.app.test_client().post("/login", data={"usuario": "admin", "clave": "mala"})
        self.assertIn("incorrectos", r.get_data(as_text=True))

    def test_tecnico_no_borra(self):
        self.j(self.c.post("/api/usuarios", json={"usuario": "tec", "nombre": "Tec", "clave": "12345678"}), 201)
        t = A.app.test_client()
        t.post("/login", data={"usuario": "tec", "clave": "12345678"})
        aid = self.j(t.post("/api/activos", json={"numero_activo": "A1"}), 201)["data"]["id"]
        self.assertEqual(t.delete(f"/api/activos/{aid}").status_code, 403)

    def test_formulario_sin_json_rechazado(self):
        r = self.c.post("/api/activos", data={"numero_activo": "X"})
        self.assertEqual(r.status_code, 400)


class TestActivos(Base):
    def test_crear_editar_auditoria(self):
        aid = self.j(self.c.post("/api/activos", json={"numero_activo": "CCSS-001", "area": "Farmacia",
                                                       "ram_gb": "8,5"}), 201)["data"]["id"]
        a = self.j(self.c.get(f"/api/activos/{aid}"))["data"]
        self.assertEqual(a["ram_gb"], 8.5)
        r = self.j(self.c.put(f"/api/activos/{aid}", json={"area": "Laboratorio"}))
        self.assertIn("Farmacia", r["data"]["cambios"])
        ev = self.j(self.c.get(f"/api/activos/{aid}/bitacora"))["data"]
        self.assertEqual([e["tipo"] for e in ev], ["Traslado", "Inventario"])

    def test_duplicado_y_obligatorio(self):
        self.j(self.c.post("/api/activos", json={"numero_activo": "A1"}), 201)
        self.j(self.c.post("/api/activos", json={"numero_activo": "a1"}), 409)
        self.j(self.c.post("/api/activos", json={"numero_activo": "  "}), 400)
        self.j(self.c.post("/api/activos", json={"numero_activo": "A2", "estado": "Robado"}), 400)

    def test_busqueda_y_paginacion(self):
        for i in range(30):
            self.c.post("/api/activos", json={"numero_activo": f"A{i:02}", "area": "TI" if i % 2 else "RRHH"})
        r = self.j(self.c.get("/api/activos?area=TI&per=10&page=2"))
        self.assertEqual(r["total"], 15)
        self.assertEqual(len(r["data"]), 5)
        self.assertEqual(self.j(self.c.get("/api/activos?q=A0"))["total"], 10)

    def test_inyeccion_en_orden_ignorada(self):
        self.j(self.c.get("/api/activos?orden=id;DROP TABLE activos"))
        self.j(self.c.get("/api/activos"))


class TestBitacora(Base):
    def test_evento_y_cambio_estado(self):
        aid = self.j(self.c.post("/api/activos", json={"numero_activo": "B1"}), 201)["data"]["id"]
        self.j(self.c.post(f"/api/activos/{aid}/bitacora", json={"tipo": "Incidente", "descripcion": "No enciende",
               "fecha": "2026-11-10T08:30", "tiempo_min": "45", "nuevo_estado": "En mantenimiento"}), 201)
        a = self.j(self.c.get(f"/api/activos/{aid}"))["data"]
        self.assertEqual(a["estado"], "En mantenimiento")
        g = self.j(self.c.get("/api/bitacora?tipo=Incidente&desde=2026-11-10&hasta=2026-11-10"))["data"]
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0]["fecha"], "2026-11-10 08:30:00")

    def test_validaciones(self):
        aid = self.j(self.c.post("/api/activos", json={"numero_activo": "B2"}), 201)["data"]["id"]
        self.j(self.c.post(f"/api/activos/{aid}/bitacora", json={"descripcion": ""}), 400)
        self.j(self.c.post(f"/api/activos/{aid}/bitacora", json={"descripcion": "x", "tipo": "Hack"}), 400)
        self.j(self.c.post(f"/api/activos/{aid}/bitacora", json={"descripcion": "x", "tiempo_min": "abc"}), 400)
        self.j(self.c.post("/api/activos/999/bitacora", json={"descripcion": "x"}), 404)

    def test_panel(self):
        self.c.post("/api/activos", json={"numero_activo": "P1", "area": "TI"})
        d = self.j(self.c.get("/api/panel"))["data"]
        self.assertEqual(d["total"], 1)
        self.assertEqual(d["por_area"][0]["area"], "TI")


class TestSoporteTI(Base):
    def test_map_sysinfo(self):
        m = A.map_sysinfo(FICHA)
        self.assertEqual(m["so"], "Microsoft Windows 11 Pro 23H2")
        self.assertEqual(m["almacenamiento"], "NVMe KIOXIA (477 GB)")
        self.assertEqual(m["ip"], "10.1.2.3")
        self.assertNotIn("area", m)

    def test_importar_con_token_crea_y_actualiza(self):
        with A.app.app_context():
            tok = A.ajuste("api_token")
        anon = A.app.test_client()
        self.j(anon.post("/api/importar", json={"numero_activo": "X", "ficha": FICHA}), 401)
        self.j(anon.post("/api/importar", json={"numero_activo": "X", "ficha": FICHA}, headers={"X-API-Token": "malo"}), 401)
        h = {"X-API-Token": tok}
        r = self.j(anon.post("/api/importar", json={"numero_activo": "CCSS-77", "area": "Rayos X", "ficha": FICHA}, headers=h))
        self.assertEqual(r["data"]["accion"], "creado")
        r = self.j(anon.post("/api/importar", json={"numero_activo": "CCSS-77", "ficha": {**FICHA, "RamGB": 32},
                                                    "nota": "Ampliación RAM"}, headers=h))
        self.assertEqual(r["data"]["accion"], "actualizado")
        a = self.j(self.c.get(f"/api/activos/{r['data']['id']}"))["data"]
        self.assertEqual((a["ram_gb"], a["area"], a["ficha"]["Model"]), (32, "Rayos X", "OptiPlex 7090"))
        ev = self.j(self.c.get(f"/api/activos/{a['id']}/bitacora"))["data"]
        self.assertTrue(any("RAM" in e["descripcion"] for e in ev))

    def test_importar_requiere_numero(self):
        self.j(self.c.post("/api/importar", json={"ficha": FICHA}), 400)

    def test_mapear_ficha(self):
        d = self.j(self.c.post("/api/mapear_ficha", json={"numero_activo": "Z9", "ficha": FICHA}))["data"]
        self.assertEqual(d["campos"]["numero_activo"], "Z9")
        self.j(self.c.post("/api/mapear_ficha", json={"foo": 1}), 400)


class TestExportar(Base):
    def test_excel(self):
        self.c.post("/api/activos", json={"numero_activo": "E1"})
        for url in ("/exportar/activos", "/exportar/bitacora"):
            r = self.c.get(url)
            self.assertEqual(r.status_code, 200)
            self.assertIn("attachment", r.headers["Content-Disposition"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
