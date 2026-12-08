"""Pruebas automáticas de la API.  Ejecutar desde backend:  python -m pytest -q

Usan una base temporal; con TEST_DATABASE_URL se pueden correr contra PostgreSQL (se BORRAN sus tablas).
"""
import io
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
_carpeta = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{_carpeta}/prueba.db"
os.environ["SECRET_KEY"] = "clave-solo-para-pruebas-0123456789-abcdefgh"
os.environ["ENTORNO"] = "desarrollo"
os.environ["ADMIN_USUARIO"] = "admin"
os.environ["ADMIN_PASSWORD"] = "AdminPrueba123"
os.environ["DEMO_PASSWORD"] = "DemoPrueba123"

from fastapi.testclient import TestClient  # noqa: E402

import seed  # noqa: E402
from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import geometry, importers, interpolation, units  # noqa: E402

EJEMPLOS = RAIZ.parent / "datos_ejemplo"
AYER = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")


@pytest.fixture(scope="session")
def cliente():
    Base.metadata.drop_all(engine)
    sys.argv = ["seed.py", "--demo"]
    seed.main()
    with TestClient(app) as c:
        yield c


def entrar(c, usuario, clave="DemoPrueba123"):
    r = c.post("/api/auth/login", json={"usuario": usuario, "password": clave})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="session")
def roles(cliente):
    return {"admin": entrar(cliente, "admin", "AdminPrueba123"),
            **{u: entrar(cliente, u) for u in ("tecnico", "analista", "consulta")}}


# ---------------- cálculos ----------------

def test_interpolacion_respeta_estaciones():
    xy = np.array([[0, 0], [4, 0], [0, 4], [4, 4], [2, 1.0]])
    z = np.array([10, 20, 30, 40, 18.0])
    np.testing.assert_allclose(interpolation.idw(xy, z, xy), z)
    np.testing.assert_allclose(interpolation.kriging(xy, z, xy)[0], z, atol=1e-6)
    centro = interpolation.idw(np.array([[0, 0], [2, 0.0]]), np.array([10, 30.0]), np.array([[1, 0.0]]))
    assert centro[0] == pytest.approx(20)
    assert interpolation.validacion_cruzada("kriging", xy, z) > 0


def test_unidades_y_viento():
    assert units.a_ugm3(1, "ppm", 46.0055) == pytest.approx(1881.6, abs=0.1)
    assert units.a_ugm3(1000, "ppb", 46.0055) == pytest.approx(1881.6, abs=0.1)
    with pytest.raises(ValueError):
        units.a_ugm3(1, "ppm", None)
    assert units.direccion_a_grados("SO") == 225 == units.direccion_a_grados("sw")
    assert units.viento_a_ms(36, "km/h") == pytest.approx(10)
    for malo in ("abc", "", "nan", "inf", None):
        with pytest.raises(ValueError):
            units.numero(malo)


def test_geometria():
    cuadro = [[16.0, -93.0], [16.0, -92.9], [16.1, -92.9], [16.1, -93.0]]
    assert geometry.area_km2(cuadro) == pytest.approx(118.3, rel=0.01)
    dentro = geometry.dentro_poligono(np.array([16.05, 16.2]), np.array([-92.95, -92.95]), cuadro)
    assert dentro.tolist() == [True, False]
    with pytest.raises(ValueError):
        geometry.validar_poligono([[0, 1], [1, 2], [0, 2], [1, 1]])  # lados cruzados
    with pytest.raises(ValueError):
        geometry.validar_coordenada(95, 0)


def test_geotiff_y_hgt():
    from PIL import Image
    from PIL.TiffImagePlugin import ImageFileDirectory_v2
    datos = np.arange(20, dtype=np.float32).reshape(4, 5) + 500
    ifd = ImageFileDirectory_v2()
    ifd[33550] = (0.01, 0.01, 0.0)
    ifd.tagtype[33550] = 12
    ifd[33922] = (0.0, 0.0, 0.0, -93.1, 16.8, 0.0)
    ifd.tagtype[33922] = 12
    b = io.BytesIO()
    Image.fromarray(datos).save(b, "TIFF", tiffinfo=ifd)
    r = importers.leer_dem("a.tif", b.getvalue())
    assert r["lat_max"] == pytest.approx(16.795) and r["lon_min"] == pytest.approx(-93.095)
    assert r["z"][-1, 0] == 500  # la primera fila del archivo es el norte
    h = np.full((3, 3), 100, dtype=">i2")
    h[0, 0] = -32768
    r = importers.leer_dem("N16W094.hgt", h.tobytes())
    assert (r["lat_min"], r["lon_min"]) == (16, -94) and r["z"].min() == 100


# ---------------- seguridad (RF-10) ----------------

def test_sesion_y_roles(cliente, roles):
    assert cliente.get("/api/estaciones").status_code == 401
    assert cliente.post("/api/auth/login", json={"usuario": "admin", "password": "mala"}).status_code == 401
    assert cliente.get("/api/usuarios", headers=roles["tecnico"]).status_code == 403
    assert cliente.get("/api/mediciones", headers=roles["consulta"]).status_code == 403
    assert cliente.post("/api/mediciones", headers=roles["analista"], json={
        "estacion_id": 1, "contaminante": "PM2.5", "fecha_hora": f"{AYER}T10:10", "valor": 1}).status_code == 403
    assert cliente.get("/api/analisis/comparar?contaminante=PM2.5&fechas=2026-01-01&fechas=2026-01-02",
                       headers=roles["tecnico"]).status_code == 403
    assert cliente.get("/api/mapas/interpolacion?contaminante=PM2.5", headers=roles["consulta"]).status_code == 200
    token = entrar(cliente, "consulta")
    assert cliente.post("/api/auth/logout", headers=token).status_code == 200
    assert cliente.get("/api/auth/yo", headers=token).status_code == 401
    roles["consulta"] = entrar(cliente, "consulta")


def test_usuarios_y_configuracion(cliente, roles):
    a = roles["admin"]
    r = cliente.post("/api/usuarios", headers=a, json={"usuario": "Nuevo.Uno", "nombre": "Nuevo", "rol": "consulta", "password": "corta"})
    assert r.status_code == 400
    r = cliente.post("/api/usuarios", headers=a, json={"usuario": "Nuevo.Uno", "nombre": "Nuevo", "rol": "consulta", "password": "Clave1234"})
    assert r.status_code == 201
    uid, tk = r.json()["id"], entrar(cliente, "nuevo.uno", "Clave1234")
    r = cliente.put(f"/api/usuarios/{uid}", headers=a, json={"nombre": "Nuevo", "rol": "analista", "activo": False})
    assert r.status_code == 200 and cliente.get("/api/auth/yo", headers=tk).status_code == 401
    assert cliente.delete(f"/api/usuarios/{uid}", headers=a).status_code == 200
    yo = cliente.get("/api/auth/yo", headers=a).json()
    assert cliente.delete(f"/api/usuarios/{yo['id']}", headers=a).status_code == 400
    r = cliente.put("/api/contaminantes/PM2.5", headers=a, json={
        "minimo": 0, "maximo": 900, "umbral_moderado": 50, "umbral_malo": 40, "umbral_muy_malo": 90})
    assert r.status_code == 422 and "orden" in r.json()["detail"]


# ---------------- geografía y terreno (RF-01, RF-02) ----------------

def test_geografia(cliente, roles):
    t = roles["tecnico"]
    r = cliente.post("/api/puntos", headers=t, json={"nombre": "x", "latitud": 120, "longitud": 0})
    assert r.status_code == 400
    r = cliente.post("/api/puntos", headers=t, json={"nombre": "x", "latitud": 16.7, "longitud": -93.1, "elevacion": 500})
    pid = r.json()["id"]
    assert cliente.put(f"/api/puntos/{pid}", headers=t, json={"nombre": "y", "latitud": 16.7, "longitud": -93.1}).json()["nombre"] == "y"
    assert cliente.delete(f"/api/puntos/{pid}", headers=t).status_code == 200
    for archivo, puntos, zonas in (("puntos.csv", 10, 0), ("puntos.xlsx", 10, 0), ("puntos.kml", 5, 0), ("zona_y_punto.geojson", 1, 1)):
        r = cliente.post("/api/puntos/importar", headers=t, files={"archivo": (archivo, (EJEMPLOS / archivo).read_bytes())})
        assert r.status_code == 200, r.text
        assert (r.json()["puntos"], r.json()["zonas"], r.json()["total_errores"]) == (puntos, zonas, 0), (archivo, r.json())
    mala = b"nombre;latitud;longitud;elevacion\nA;16,7;-93,1;500,5\nB;999;-93;1\n"
    r = cliente.post("/api/puntos/importar", headers=t, files={"archivo": ("m.csv", mala)}).json()
    assert r["puntos"] == 1 and r["total_errores"] == 1
    z = cliente.post("/api/zonas", headers=t, json={"nombre": "Prueba", "poligono": [[16.7, -93.1], [16.8, -93.1], [16.8, -93.0]]})
    assert z.status_code == 201 and z.json()["area_km2"] > 0
    assert cliente.delete(f"/api/zonas/{z.json()['id']}", headers=t).status_code == 200


def test_terreno(cliente, roles):
    t = roles["tecnico"]
    r = cliente.post("/api/dem", headers=t, files={"archivo": ("relieve_sintetico.asc", (EJEMPLOS / "relieve_sintetico.asc").read_bytes())})
    assert r.status_code == 201, r.text
    v = cliente.get(f"/api/terreno?dem_id={r.json()['id']}&contaminante=PM2.5", headers=roles["consulta"])
    assert v.status_code == 200, v.text
    j = v.json()
    assert len(j["elevaciones"]) == len(j["latitudes"]) and j["estaciones"] and j["contaminacion"]
    j = cliente.get("/api/terreno", headers=t).json()
    assert "puntos" in j["origen"]
    assert cliente.post("/api/dem", headers=t, files={"archivo": ("x.asc", b"hola")}).status_code == 400
    assert cliente.delete(f"/api/dem/{r.json()['id']}", headers=t).status_code == 200


# ---------------- estaciones y capturas (RF-03, 04, 05) ----------------

def test_estaciones(cliente, roles):
    a = roles["admin"]
    nueva = {"codigo": "est-99", "nombre": "Temporal", "latitud": 16.7, "longitud": -93.1, "elevacion": 500}
    assert cliente.post("/api/estaciones", headers=roles["tecnico"], json=nueva).status_code == 403
    r = cliente.post("/api/estaciones", headers=a, json=nueva)
    assert r.status_code == 201 and r.json()["codigo"] == "EST-99"
    assert cliente.post("/api/estaciones", headers=a, json=nueva).status_code == 409
    eid = r.json()["id"]
    assert cliente.patch(f"/api/estaciones/{eid}/estado", headers=a, json={"activa": False}).json()["activa"] is False
    assert cliente.delete(f"/api/estaciones/{eid}", headers=a).status_code == 200
    assert cliente.delete("/api/estaciones/1", headers=a).status_code == 409
    assert cliente.get("/api/estaciones/1/historial", headers=a).json()["mediciones"]


def test_mediciones(cliente, roles):
    t = roles["tecnico"]
    base = {"estacion_id": 1, "contaminante": "NO2", "fecha_hora": f"{AYER}T10:10", "valor": 0.05, "unidad": "ppm"}
    r = cliente.post("/api/mediciones", headers=t, json=base)
    assert r.status_code == 201 and r.json()["valor_ugm3"] == pytest.approx(94.08, abs=0.1)
    assert cliente.post("/api/mediciones", headers=t, json=base).status_code == 409
    for cambio in ({"valor": "abc"}, {"valor": -1}, {"valor": 500}, {"contaminante": "PM10"}, {"fecha_hora": "2099-01-01T00:00"}):
        assert cliente.post("/api/mediciones", headers=t, json={**base, "fecha_hora": f"{AYER}T11:11", **cambio}).status_code == 400, cambio
    mid = r.json()["id"]
    r = cliente.put(f"/api/mediciones/{mid}", headers=t, json={**base, "valor": 0.04})
    assert r.status_code == 200 and r.json()["modificado_en"]
    assert cliente.delete(f"/api/mediciones/{mid}", headers=t).status_code == 200
    archivo = {"archivo": ("mediciones.csv", (EJEMPLOS / "mediciones.csv").read_bytes())}
    r = cliente.post("/api/mediciones/importar", headers=t, files=archivo).json()
    assert r["importadas"] == 16 and r["total_errores"] == 2, r
    assert cliente.post("/api/mediciones/importar", headers=t, files=archivo).json()["importadas"] == 0


def test_meteorologia(cliente, roles):
    t = roles["tecnico"]
    x = {"estacion_id": 1, "fecha_hora": f"{AYER}T10:10", "temperatura": 25, "viento_velocidad": 36, "viento_unidad": "km/h", "viento_direccion": "NE"}
    r = cliente.post("/api/meteorologia", headers=t, json=x)
    assert r.status_code == 201 and r.json()["viento_velocidad"] == 10 and r.json()["viento_direccion"] == 45
    assert cliente.post("/api/meteorologia", headers=t, json={**x, "fecha_hora": f"{AYER}T12:12", "temperatura": 99}).status_code == 400
    r = cliente.post("/api/meteorologia/importar", headers=t, files={"archivo": ("m.csv", (EJEMPLOS / "meteorologia.csv").read_bytes())}).json()
    assert r["importadas"] == 8 and r["total_errores"] == 0, r
    c = cliente.get("/api/analisis/correlacion?contaminante=PM2.5&variable=viento_velocidad", headers=roles["analista"]).json()
    assert c["n"] > 100 and -1 <= c["r"] <= 1


# ---------------- mapas, análisis y reportes (RF-06 a RF-09) ----------------

@pytest.mark.parametrize("metodo", ["idw", "kriging"])
@pytest.mark.parametrize("gas", ["PM2.5", "PM10", "NO2", "SO2", "CO", "O3"])
def test_mapas(cliente, roles, metodo, gas):
    r = cliente.get(f"/api/mapas/interpolacion?contaminante={gas}&metodo={metodo}&zona_id=1&resolucion=40", headers=roles["analista"])
    assert r.status_code == 200, r.text
    m = r.json()
    planos = [v for f in m["valores"] for v in f if v is not None]
    assert planos and min(planos) >= 0 and None in [v for f in m["valores"] for v in f]
    assert m["calculo"]["valor_promedio_integral"] == pytest.approx(m["estadisticas"]["promedio"], rel=1e-3)
    assert m["zonas_mayor_concentracion"]["zonas"] and m["estadisticas"]["rmse_validacion_cruzada"] is not None


def test_exportar_y_reportes(cliente, roles):
    a = roles["analista"]
    for formato, firma in (("png", b"\x89PNG"), ("pdf", b"%PDF")):
        for escala in ("continua", "niveles"):
            r = cliente.get(f"/api/mapas/exportar?contaminante=PM10&formato={formato}&escala={escala}&zona_id=1", headers=a)
            assert r.status_code == 200 and r.content.startswith(firma)
    assert cliente.get("/api/mapas/exportar?contaminante=PM10", headers=roles["consulta"]).status_code == 403
    for ruta in ("contaminante?contaminante=NO2", "estacion?estacion_id=1", "zonas-criticas?contaminante=PM2.5"):
        for formato, firma in (("pdf", b"%PDF"), ("xlsx", b"PK")):
            r = cliente.get(f"/api/reportes/{ruta}&formato={formato}", headers=roles["consulta"])
            assert r.status_code == 200 and r.content.startswith(firma), (ruta, r.text[:300])
    r = cliente.get("/api/mapas/interpolacion?contaminante=PM2.5&desde=2000-01-01&hasta=2000-01-02", headers=a)
    assert r.status_code == 422 and "3 estaciones" in r.json()["detail"]


def test_temporal(cliente, roles):
    a = roles["analista"]
    for g in ("dia", "semana", "mes", "anio"):
        j = cliente.get(f"/api/analisis/series?contaminante=PM2.5&agrupacion={g}", headers=a).json()
        assert j["periodos"], g
    d1 = (datetime.now() - timedelta(days=15)).strftime("%Y-%m-%d")
    d2 = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    j = cliente.get(f"/api/analisis/comparar?contaminante=PM2.5&fechas={d1}&fechas={d2}&fechas={AYER}", headers=a).json()
    assert len(j["periodos"]) == 3 and len(j["estaciones"]) == 8
    assert cliente.get(f"/api/analisis/comparar?contaminante=PM2.5&fechas={d1}", headers=a).status_code in (400, 422)
    assert cliente.get("/api/analisis/panel", headers=roles["consulta"]).json()["totales"]["estaciones"] == 8
    assert cliente.get("/api/analisis/estadisticas?contaminante=CO", headers=a).json()["general"]["n"] > 0
    assert cliente.get("/api/salud").json()["estado"] == "ok"


def test_login_se_bloquea(cliente):
    for _ in range(5):
        cliente.post("/api/auth/login", json={"usuario": "atacante", "password": "x"})
    assert cliente.post("/api/auth/login", json={"usuario": "atacante", "password": "x"}).status_code == 429
