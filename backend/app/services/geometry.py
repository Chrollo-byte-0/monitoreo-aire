"""Cálculos geográficos sencillos (válidos para zonas de estudio de escala regional)."""
import math

import numpy as np

KM_POR_GRADO_LAT = 110.574
KM_POR_GRADO_LON = 111.320  # en el ecuador; se multiplica por cos(latitud)


def validar_coordenada(lat: float, lon: float) -> None:
    if not -90 <= lat <= 90:
        raise ValueError(f"Latitud fuera de rango (-90 a 90): {lat}")
    if not -180 <= lon <= 180:
        raise ValueError(f"Longitud fuera de rango (-180 a 180): {lon}")
    if lat == 0 and lon == 0:
        raise ValueError("La coordenada (0, 0) suele indicar un dato vacío")


def validar_elevacion(m: float | None) -> None:
    if m is not None and not -500 <= m <= 9000:
        raise ValueError(f"Elevación fuera de rango (-500 a 9000 m.s.n.m.): {m}")


def _cruzan(p1, p2, p3, p4) -> bool:
    def giro(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return giro(p3, p4, p1) * giro(p3, p4, p2) < 0 and giro(p1, p2, p3) * giro(p1, p2, p4) < 0


def validar_poligono(vertices) -> list[list[float]]:
    puntos = []
    for v in vertices:
        lat, lon = float(v[0]), float(v[1])
        validar_coordenada(lat, lon)
        if not puntos or puntos[-1] != [lat, lon]:
            puntos.append([lat, lon])
    if len(puntos) > 1 and puntos[0] == puntos[-1]:
        puntos.pop()
    if len({tuple(p) for p in puntos}) < 3:
        raise ValueError("Un polígono necesita al menos 3 vértices distintos")
    if len(puntos) > 500:
        raise ValueError("El polígono tiene demasiados vértices (máximo 500)")
    n = len(puntos)
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if _cruzan(puntos[i], puntos[(i + 1) % n], puntos[j], puntos[(j + 1) % n]):
                raise ValueError("Los lados del polígono no deben cruzarse")
    if area_km2(puntos) < 1e-6:
        raise ValueError("El polígono no encierra ninguna superficie")
    return puntos


def a_km(lat, lon, lat0: float, lon0: float):
    """Proyección equirectangular local: grados -> kilómetros respecto a (lat0, lon0)."""
    x = (np.asarray(lon, float) - lon0) * KM_POR_GRADO_LON * math.cos(math.radians(lat0))
    y = (np.asarray(lat, float) - lat0) * KM_POR_GRADO_LAT
    return x, y


def area_km2(puntos) -> float:
    """Fórmula del área de Gauss (shoelace) sobre las coordenadas proyectadas."""
    lat0 = sum(p[0] for p in puntos) / len(puntos)
    lon0 = sum(p[1] for p in puntos) / len(puntos)
    x, y = a_km([p[0] for p in puntos], [p[1] for p in puntos], lat0, lon0)
    return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2)


def dentro_poligono(lat: np.ndarray, lon: np.ndarray, poligono) -> np.ndarray:
    """Algoritmo del rayo (par/impar), vectorizado."""
    dentro = np.zeros(lat.shape, dtype=bool)
    n = len(poligono)
    for i in range(n):
        lat1, lon1 = poligono[i]
        lat2, lon2 = poligono[(i + 1) % n]
        if lat1 == lat2:
            continue
        cruza = (lat1 > lat) != (lat2 > lat)
        lon_cruce = lon1 + (lat - lat1) * (lon2 - lon1) / (lat2 - lat1)
        dentro ^= cruza & (lon < lon_cruce)
    return dentro


def distancia_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distancia de Haversine."""
    f1, f2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((f2 - f1) / 2) ** 2
         + math.cos(f1) * math.cos(f2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 6371.0 * 2 * math.asin(math.sqrt(a))
