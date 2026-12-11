"""Arranca Bitácora TI en la red local. Uso: python servidor.py [--puerto 5000]"""
import argparse
import socket

from app import DB_PATH, app


def ips_locales() -> list[str]:
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except socket.gaierror:
        pass
    try:  # IP de la interfaz con ruta por defecto (no envía datos)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return sorted(i for i in ips if not i.startswith("127.")) or ["127.0.0.1"]


def main():
    ap = argparse.ArgumentParser(description="Servidor Bitácora TI")
    ap.add_argument("--puerto", type=int, default=5000)
    ap.add_argument("--host", default="0.0.0.0")
    a = ap.parse_args()
    print("\n  ==============================================")
    print("   BITÁCORA TI - servidor en ejecución")
    print("  ==============================================")
    for ip in ips_locales():
        print(f"   Acceso en red:  http://{ip}:{a.puerto}")
    print(f"   En este equipo: http://localhost:{a.puerto}")
    print(f"   Base de datos:  {DB_PATH}")
    print("   Cierre esta ventana para detener el servidor.\n")
    try:
        from waitress import serve
        serve(app, host=a.host, port=a.puerto, threads=8)
    except ImportError:
        print("   [Aviso] Waitress no está instalado; usando el servidor de desarrollo de Flask.\n")
        app.run(host=a.host, port=a.puerto)


if __name__ == "__main__":
    main()
