"""Superficie de contaminación C(x, y): interpolación, cálculo multivariable y zonas críticas."""
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Contaminante, Estacion, Medicion, Zona
from ..routers.common import filtrar_fechas
from . import geometry, interpolation

NIVELES = ["Bueno", "Moderado", "Malo", "Muy malo"]
COLORES_NIVEL = ["#0aac23", "#fbb315", "#f18a59", "#dc3c3d"]
# Escala continua de un solo tono (claro -> oscuro)
COLORES_CONTINUOS = ["#fff1e6", "#ffd3b0", "#fbac75", "#f47230", "#c9511a", "#93360b", "#5c1f03"]
AGREGACIONES = {"promedio": np.mean, "maximo": np.max, "ultimo": lambda v: v[-1]}


def nivel(valor: float, c: Contaminante) -> int:
    return int(valor >= c.umbral_moderado) + int(valor >= c.umbral_malo) + int(valor >= c.umbral_muy_malo)


def niveles_de(c: Contaminante) -> list[dict]:
    limites = [0, c.umbral_moderado, c.umbral_malo, c.umbral_muy_malo, None]
    return [{"nombre": NIVELES[i], "desde": limites[i], "hasta": limites[i + 1], "color": COLORES_NIVEL[i]}
            for i in range(4)]


def valores_por_estacion(db: Session, codigo: str, desde, hasta, agregacion: str) -> list[dict]:
    """Resume las mediciones del periodo en un valor por estación activa."""
    q = (select(Medicion.estacion_id, Medicion.valor_ugm3, Medicion.fecha_hora)
         .join(Estacion).where(Medicion.contaminante == codigo, Estacion.activa.is_(True)))
    q = filtrar_fechas(q, Medicion.fecha_hora, desde, hasta).order_by(Medicion.fecha_hora)
    grupos: dict[int, list] = {}
    for estacion_id, valor, _ in db.execute(q):
        grupos.setdefault(estacion_id, []).append(valor)
    salida = []
    for e in db.scalars(select(Estacion).where(Estacion.id.in_(grupos)).order_by(Estacion.codigo)):
        v = np.array(grupos[e.id])
        salida.append({"id": e.id, "codigo": e.codigo, "nombre": e.nombre, "latitud": e.latitud,
                       "longitud": e.longitud, "elevacion": e.elevacion,
                       "valor": float(AGREGACIONES[agregacion](v)), "maximo": float(v.max()),
                       "minimo": float(v.min()), "promedio": float(v.mean()), "n": len(v)})
    return salida


def puntos_xy(estaciones, lat0, lon0):
    xy = np.column_stack(geometry.a_km([e["latitud"] for e in estaciones],
                                       [e["longitud"] for e in estaciones], lat0, lon0))
    return xy, np.array([e["valor"] for e in estaciones])


def estimar_en(estaciones, lats: np.ndarray, lons: np.ndarray, metodo: str, potencia: float):
    """Estima C en puntos arbitrarios (usado por el mapa y por la vista 3D)."""
    lat0 = float(np.mean([e["latitud"] for e in estaciones]))
    lon0 = float(np.mean([e["longitud"] for e in estaciones]))
    xy, z = puntos_xy(estaciones, lat0, lon0)
    destino = np.column_stack(geometry.a_km(lats.ravel(), lons.ravel(), lat0, lon0))
    variograma = interpolation.ajustar_variograma(xy, z) if metodo == "kriging" and np.ptp(z) >= 1e-9 else None
    valores, desviacion = [], []
    for i in range(0, len(destino), 2000):  # por bloques para no agotar memoria
        if metodo == "kriging":
            v, s, _ = interpolation.kriging(xy, z, destino[i:i + 2000], variograma)
            desviacion.append(s)
        else:
            v = interpolation.idw(xy, z, destino[i:i + 2000], potencia)
        valores.append(v)
    valores = np.maximum(np.concatenate(valores), 0).reshape(lats.shape)  # no hay concentraciones negativas
    desviacion = np.concatenate(desviacion).reshape(lats.shape) if desviacion else None
    rmse = interpolation.validacion_cruzada(metodo, xy, z, potencia)
    return valores, desviacion, variograma, rmse


def componentes(mascara: np.ndarray) -> list[list[tuple[int, int]]]:
    """Agrupa celdas contiguas (8 vecinas) con un recorrido en anchura."""
    vistas = np.zeros(mascara.shape, bool)
    grupos = []
    for inicio in zip(*np.nonzero(mascara)):
        if vistas[inicio]:
            continue
        vistas[inicio] = True
        pila, grupo = [inicio], []
        while pila:
            f, c = pila.pop()
            grupo.append((int(f), int(c)))
            for df in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    a, b = f + df, c + dc
                    if 0 <= a < mascara.shape[0] and 0 <= b < mascara.shape[1] and mascara[a, b] and not vistas[a, b]:
                        vistas[a, b] = True
                        pila.append((a, b))
        grupos.append(grupo)
    return grupos


def _zonas(mascara, valores, lats, lons, area_celda, c, estaciones) -> list[dict]:
    salida = []
    for grupo in componentes(mascara):
        f, col = np.array([g[0] for g in grupo]), np.array([g[1] for g in grupo])
        v = valores[f, col]
        k = int(v.argmax())
        lat_max, lon_max = float(lats[f[k]]), float(lons[col[k]])
        cercana = min(estaciones, key=lambda e: geometry.distancia_km(lat_max, lon_max, e["latitud"], e["longitud"]))
        salida.append({
            "latitud": float(np.average(lats[f], weights=v + 1e-9)),
            "longitud": float(np.average(lons[col], weights=v + 1e-9)),
            "punto_maximo": [lat_max, lon_max], "maximo": float(v.max()), "promedio": float(v.mean()),
            "area_km2": float(len(grupo) * area_celda), "nivel": nivel(float(v.max()), c),
            "nivel_nombre": NIVELES[nivel(float(v.max()), c)],
            "estacion_cercana": cercana["codigo"],
            "distancia_km": geometry.distancia_km(lat_max, lon_max, cercana["latitud"], cercana["longitud"]),
            "celdas": [[int(a), int(b)] for a, b in grupo],
        })
    salida.sort(key=lambda z: z["maximo"], reverse=True)
    for i, z in enumerate(salida, start=1):
        z["numero"] = i
    return salida


def generar(db: Session, c: Contaminante, desde, hasta, metodo="idw", potencia=2.0, agregacion="promedio",
            zona: Zona | None = None, resolucion: int = 70, umbral: int = 1) -> dict:
    estaciones = valores_por_estacion(db, c.codigo, desde, hasta, agregacion)
    if len({(e["latitud"], e["longitud"]) for e in estaciones}) < 3:
        raise ValueError(f"Se necesitan mediciones de {c.codigo} en al menos 3 estaciones activas dentro del "
                         f"periodo (hay {len(estaciones)})")
    if zona:
        lats_p, lons_p = [p[0] for p in zona.poligono], [p[1] for p in zona.poligono]
        la0, la1, lo0, lo1 = min(lats_p), max(lats_p), min(lons_p), max(lons_p)
    else:
        la = [e["latitud"] for e in estaciones]
        lo = [e["longitud"] for e in estaciones]
        ml, mo = max((max(la) - min(la)) * 0.15, 0.01), max((max(lo) - min(lo)) * 0.15, 0.01)
        la0, la1, lo0, lo1 = min(la) - ml, max(la) + ml, min(lo) - mo, max(lo) + mo
    ancho = (lo1 - lo0) * geometry.KM_POR_GRADO_LON * np.cos(np.radians((la0 + la1) / 2))
    alto = (la1 - la0) * geometry.KM_POR_GRADO_LAT
    if ancho >= alto:
        ncols, nfilas = resolucion, max(10, int(round(resolucion * alto / ancho)))
    else:
        nfilas, ncols = resolucion, max(10, int(round(resolucion * ancho / alto)))
    paso_lat, paso_lon = (la1 - la0) / nfilas, (lo1 - lo0) / ncols
    lats = la0 + paso_lat * (np.arange(nfilas) + 0.5)  # centros de celda; fila 0 = sur
    lons = lo0 + paso_lon * (np.arange(ncols) + 0.5)
    malla_lon, malla_lat = np.meshgrid(lons, lats)
    valores, desviacion, variograma, rmse = estimar_en(estaciones, malla_lat, malla_lon, metodo, potencia)
    dentro = geometry.dentro_poligono(malla_lat, malla_lon, zona.poligono) if zona else np.ones(valores.shape, bool)
    if not dentro.any():
        raise ValueError("La zona seleccionada es demasiado pequeña para la resolución elegida")

    # ---- Cálculo de varias variables sobre C(x, y) ----
    dx, dy = ancho / ncols, alto / nfilas  # km
    area_celda = dx * dy
    integral = float(valores[dentro].sum() * area_celda)  # ∬ C dA (suma de Riemann, punto medio)
    area = float(dentro.sum() * area_celda)
    dc_dy, dc_dx = np.gradient(valores, dy, dx)  # derivadas parciales
    magnitud = np.hypot(dc_dx, dc_dy)
    salto = max(1, max(nfilas, ncols) // 12)
    flechas = [{"latitud": float(lats[f]), "longitud": float(lons[k]), "dx": float(dc_dx[f, k]),
                "dy": float(dc_dy[f, k]), "magnitud": float(magnitud[f, k])}
               for f in range(salto // 2, nfilas, salto) for k in range(salto // 2, ncols, salto) if dentro[f, k]]
    ext = np.pad(valores, 1, constant_values=-np.inf)
    es_maximo = dentro.copy()
    for df in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if df or dc:
                es_maximo &= valores > ext[1 + df:1 + df + nfilas, 1 + dc:1 + dc + ncols]
    maximos = sorted(({"latitud": float(lats[f]), "longitud": float(lons[k]), "valor": float(valores[f, k]),
                       "nivel_nombre": NIVELES[nivel(float(valores[f, k]), c)]}
                      for f, k in zip(*np.nonzero(es_maximo))), key=lambda m: m["valor"], reverse=True)[:5]

    # ---- Zonas críticas (RF-07) ----
    limite = [c.umbral_moderado, c.umbral_malo, c.umbral_muy_malo][umbral - 1]
    criticas = _zonas(dentro & (valores >= limite), valores, lats, lons, area_celda, c, estaciones)
    corte = float(np.quantile(valores[dentro], 0.9))
    mayores = _zonas(dentro & (valores >= corte), valores, lats, lons, area_celda, c, estaciones)[:5]

    v = valores[dentro]
    return {
        "contaminante": c.codigo, "nombre": c.nombre, "unidad": "µg/m³", "metodo": metodo,
        "potencia": potencia if metodo == "idw" else None, "variograma": variograma,
        "agregacion": agregacion, "desde": desde, "hasta": hasta, "zona": zona.nombre if zona else None,
        "aviso": "Superficie ESTIMADA por interpolación espacial. Solo los valores en las estaciones son mediciones.",
        "limites": {"lat_min": la0, "lat_max": la1, "lon_min": lo0, "lon_max": lo1},
        "filas": nfilas, "columnas": ncols, "latitudes": lats.tolist(), "longitudes": lons.tolist(),
        "valores": [[round(float(valores[f, k]), 3) if dentro[f, k] else None for k in range(ncols)]
                    for f in range(nfilas)],
        "poligono": zona.poligono if zona else None,
        "estaciones": [{**e, "nivel_nombre": NIVELES[nivel(e["valor"], c)]} for e in estaciones],
        "estadisticas": {"minimo": float(v.min()), "maximo": float(v.max()), "promedio": float(v.mean()),
                         "desviacion_kriging_media": None if desviacion is None else float(desviacion[dentro].mean()),
                         "rmse_validacion_cruzada": rmse},
        "calculo": {"area_km2": area, "integral": integral, "valor_promedio_integral": integral / area,
                    "gradiente_maximo": float(magnitud[dentro].max()), "gradientes": flechas,
                    "maximos_locales": maximos},
        "zonas_criticas": {"umbral": limite, "nivel_minimo": NIVELES[umbral], "zonas": criticas},
        "zonas_mayor_concentracion": {"percentil": 90, "corte": corte, "zonas": mayores},
        "escala": {"minimo": float(v.min()), "maximo": float(v.max()), "continua": COLORES_CONTINUOS,
                   "niveles": niveles_de(c)},
    }
