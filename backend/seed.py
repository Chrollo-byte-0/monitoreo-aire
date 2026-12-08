"""Prepara la base de datos.

    python seed.py          crea las tablas, el catálogo y el administrador (según .env)
    python seed.py --demo   además carga datos FICTICIOS de demostración
"""
import math
import os
import random
import sys
from datetime import datetime, timedelta

import numpy as np
from sqlalchemy import func, select

from app import config
from app.database import SessionLocal
from app.main import preparar_base
from app.models import Estacion, Medicion, Meteorologia, PuntoGeografico, Usuario, Zona
from app.routers.geo import guardar_dem
from app.security import cifrar, validar_password

CLAVES_DE_EJEMPLO = {"CambiaEstaClave2026", "DemoAire2026"}

# Estaciones ficticias en los alrededores de Tuxtla Gutiérrez y Suchiapa, Chiapas.
ESTACIONES = [
    ("EST-01", "Centro (demo)", 16.7530, -93.1160), ("EST-02", "Poniente (demo)", 16.7580, -93.1710),
    ("EST-03", "Oriente (demo)", 16.7520, -93.0650), ("EST-04", "Norte (demo)", 16.7860, -93.1150),
    ("EST-05", "Sur (demo)", 16.7110, -93.1260), ("EST-06", "Chiapa de Corzo (demo)", 16.7070, -93.0160),
    ("EST-07", "Suchiapa (demo)", 16.6260, -93.0930), ("EST-08", "Corredor industrial (demo)", 16.7350, -93.1900),
]
ZONA_ESTUDIO = [[16.805, -93.215], [16.808, -93.075], [16.745, -92.995], [16.665, -93.010],
                [16.600, -93.080], [16.615, -93.140], [16.700, -93.210]]


def altura(lat, lon):
    """Relieve SINTÉTICO (no es un DEM real): valle con sierras al norte y al sur."""
    lat, lon = np.asarray(lat), np.asarray(lon)
    monte = lambda la, lo, h, r: h * np.exp(-(((lat - la) / r) ** 2 + ((lon - lo) / (r * 1.7)) ** 2))
    return (470 + monte(16.825, -93.13, 620, 0.040) + monte(16.575, -93.19, 520, 0.050)
            + monte(16.655, -92.975, 330, 0.032) - monte(16.715, -93.025, 90, 0.018)
            + 14 * np.sin(lat * 140 + lon * 60) * np.cos(lon * 110))


def crear_usuario(db, usuario, nombre, rol, clave):
    if db.scalar(select(Usuario).where(Usuario.usuario == usuario)):
        return False
    validar_password(clave)
    db.add(Usuario(usuario=usuario, nombre=nombre, rol=rol, password_hash=cifrar(clave)))
    return True


def exigir(variable):
    valor = os.getenv(variable, "")
    if not valor:
        sys.exit(f"Define {variable} en backend/.env (mira .env.example)")
    if config.ENTORNO == "produccion" and valor in CLAVES_DE_EJEMPLO:
        sys.exit(f"En producción cambia {variable}: la clave de ejemplo es pública")
    return valor


def cargar_demo(db):
    clave = exigir("DEMO_PASSWORD")
    for usuario, nombre, rol in (("tecnico", "Técnico de demostración", "tecnico"),
                                 ("analista", "Analista de demostración", "analista"),
                                 ("consulta", "Consulta de demostración", "consulta")):
        crear_usuario(db, usuario, nombre, rol, clave)
    db.commit()
    if db.scalar(select(func.count()).select_from(Estacion)):
        print("Ya hay estaciones: no se cargan de nuevo los datos de demostración.")
        return
    azar = random.Random(2026)
    zona = Zona(nombre="Valle central (demo)", descripcion="Polígono ficticio de estudio", poligono=ZONA_ESTUDIO)
    db.add(zona)
    db.flush()
    estaciones = []
    for codigo, nombre, lat, lon in ESTACIONES:
        e = Estacion(codigo=codigo, nombre=nombre, latitud=lat, longitud=lon, elevacion=round(float(altura(lat, lon)), 1),
                     descripcion="Estación ficticia para demostración", ubicacion="Chiapas, México")
        db.add(e)
        estaciones.append(e)
    for i, lat in enumerate(np.linspace(16.60, 16.81, 8)):
        for j, lon in enumerate(np.linspace(-93.21, -93.00, 8)):
            db.add(PuntoGeografico(nombre=f"P{i + 1}-{j + 1}", latitud=round(float(lat), 5),
                                   longitud=round(float(lon), 5), elevacion=round(float(altura(lat, lon)), 1),
                                   zona_id=zona.id, origen="demo"))
    db.flush()
    gla, glo = np.linspace(16.57, 16.83, 110), np.linspace(-93.23, -92.97, 110)
    mlo, mla = np.meshgrid(glo, gla)
    guardar_dem(db, "Relieve sintético de demostración",
                {"z": altura(mla, mlo).astype(np.float32), "formato": "Sintético", "lat_min": 16.57,
                 "lat_max": 16.83, "lon_min": -93.23, "lon_max": -92.97})

    # base urbana µg/m³ y focos de emisión ficticios
    base = {"PM2.5": 16, "PM10": 34, "NO2": 38, "SO2": 14, "CO": 900, "O3": 48}
    focos = {"PM2.5": (16.737, -93.187), "PM10": (16.737, -93.187), "SO2": (16.735, -93.192),
             "NO2": (16.752, -93.115), "CO": (16.752, -93.112), "O3": (16.700, -93.030)}
    ayer = (datetime.now() - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    for dia in range(29, -1, -1):
        fecha_dia = ayer - timedelta(days=dia)
        episodio = 1 + 0.9 * math.exp(-((dia - 6) / 2.5) ** 2)  # unos días con más contaminación
        for hora in range(0, 24, 3):
            fecha = fecha_dia + timedelta(hours=hora)
            punta = 1 + 0.55 * math.exp(-((hora - 8) / 2.5) ** 2) + 0.45 * math.exp(-((hora - 19) / 3) ** 2)
            viento = max(0.2, 1.2 + 2.0 * math.exp(-((hora - 15) / 4) ** 2) + azar.gauss(0, 0.5))
            dispersion = 1.35 - min(viento, 4) / 8
            for e in estaciones:
                temperatura = 23 + 7 * math.sin((hora - 9) / 24 * 2 * math.pi) - (e.elevacion - 480) / 160 + azar.gauss(0, 0.8)
                db.add(Meteorologia(estacion_id=e.id, fecha_hora=fecha, temperatura=round(temperatura, 1),
                                    viento_velocidad=round(max(0.0, viento + azar.gauss(0, 0.3)), 2),
                                    viento_direccion=round((110 + azar.gauss(0, 40)) % 360), registrado_por="demo"))
                for codigo, valor in base.items():
                    la, lo = focos[codigo]
                    cercania = math.exp(-(((e.latitud - la) / 0.05) ** 2 + ((e.longitud - lo) / 0.06) ** 2))
                    ciclo = (0.5 + 0.9 * math.exp(-((hora - 14) / 4) ** 2)) if codigo == "O3" else punta * dispersion
                    v = valor * (0.65 + 1.7 * cercania) * ciclo * episodio * max(0.5, azar.gauss(1, 0.12))
                    db.add(Medicion(estacion_id=e.id, contaminante=codigo, fecha_hora=fecha, valor=round(v, 2),
                                    unidad="µg/m³", valor_ugm3=round(v, 2), registrado_por="demo"))
    db.commit()
    print("Datos de demostración cargados (son FICTICIOS): 8 estaciones, 30 días de mediciones y clima.")


def main():
    preparar_base()
    with SessionLocal() as db:
        if not db.scalar(select(Usuario).where(Usuario.rol == "administrador")):
            clave = exigir("ADMIN_PASSWORD")
            usuario = os.getenv("ADMIN_USUARIO", "admin").lower()
            crear_usuario(db, usuario, "Administrador", "administrador", clave)
            db.commit()
            print(f"Administrador creado: {usuario} (la clave es ADMIN_PASSWORD de tu .env)")
        if "--demo" in sys.argv:
            cargar_demo(db)
    print("Base de datos lista.")


if __name__ == "__main__":
    main()
