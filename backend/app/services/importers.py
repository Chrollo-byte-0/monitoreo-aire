"""Lectura de archivos: CSV, Excel, GeoJSON, KML y modelos de elevación."""
import csv
import io
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime

import numpy as np
from openpyxl import load_workbook
from PIL import Image

from .geometry import a_km, validar_coordenada, validar_elevacion
from .interpolation import idw

MAX_FILAS = 20000
MAX_LADO_DEM = 200


def _clave(texto) -> str:
    sin_acentos = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", sin_acentos.lower()).strip("_")


def _texto(contenido: bytes) -> str:
    try:
        return contenido.decode("utf-8-sig")
    except UnicodeDecodeError:
        return contenido.decode("latin-1")


def leer_tabla(nombre: str, contenido: bytes, alias: dict[str, tuple]) -> list[tuple[int, dict]]:
    """Lee CSV o XLSX y devuelve [(número de fila, {campo: valor})] usando los alias de encabezados."""
    extension = nombre.lower().rsplit(".", 1)[-1]
    if extension == "xlsx":
        try:
            hoja = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True).active
            filas = [list(f) for _, f in zip(range(MAX_FILAS + 2), hoja.iter_rows(values_only=True))]
        except Exception:
            raise ValueError("No se pudo leer el archivo de Excel")
    elif extension in ("csv", "txt"):
        texto = _texto(contenido)
        primera = texto.split("\n", 1)[0]
        separador = max(",;\t", key=primera.count)
        filas = [f for _, f in zip(range(MAX_FILAS + 2), csv.reader(io.StringIO(texto), delimiter=separador))]
        if separador == ";":  # Excel regional: coma decimal
            filas[1:] = [[re.sub(r"^(-?\d+),(\d+)$", r"\1.\2", c.strip()) for c in f] for f in filas[1:]]
    else:
        raise ValueError("Formato no admitido. Usa .csv o .xlsx")
    if len(filas) < 2:
        raise ValueError("El archivo no tiene datos")
    if len(filas) > MAX_FILAS + 1:
        raise ValueError(f"El archivo supera el máximo de {MAX_FILAS} filas")
    encabezados = [_clave(c) for c in filas[0]]
    columnas = {}
    for campo, nombres in alias.items():
        for i, e in enumerate(encabezados):
            if e == campo or e in nombres:
                columnas[campo] = i
                break
    salida = []
    for n, fila in enumerate(filas[1:], start=2):
        if all(c is None or str(c).strip() == "" for c in fila):
            continue
        salida.append((n, {campo: fila[i] if i < len(fila) else None for campo, i in columnas.items()}))
    return salida


def leer_fecha(valor) -> datetime:
    if isinstance(valor, datetime):
        return valor.replace(microsecond=0, tzinfo=None)
    texto = str(valor or "").strip().replace("T", " ")
    for formato in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d",
                    "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(texto, formato)
        except ValueError:
            pass
    raise ValueError(f"Fecha no reconocida: '{valor}' (usa AAAA-MM-DD HH:MM)")


ALIAS_PUNTOS = {
    "nombre": ("name", "punto", "descripcion"),
    "latitud": ("lat", "latitude", "y"),
    "longitud": ("lon", "lng", "long", "longitude", "x"),
    "elevacion": ("elev", "altitud", "altura", "elevation", "msnm", "elevacion_msnm", "z"),
}


def leer_geografia(nombre: str, contenido: bytes):
    """Devuelve (puntos, polígonos, errores) desde CSV, XLSX, GeoJSON o KML."""
    extension = nombre.lower().rsplit(".", 1)[-1]
    crudos, poligonos, errores = [], [], []
    if extension in ("csv", "xlsx", "txt"):
        filas = leer_tabla(nombre, contenido, ALIAS_PUNTOS)
        if filas and not {"latitud", "longitud"} <= set(filas[0][1]):
            raise ValueError("El archivo necesita las columnas 'latitud' y 'longitud'")
        crudos = [(f"Fila {n}", d) for n, d in filas]
    elif extension in ("geojson", "json"):
        try:
            datos = json.loads(_texto(contenido))
            elementos = datos.get("features") or [datos]
            for n, el in enumerate(elementos[:MAX_FILAS], start=1):
                geom = el.get("geometry") or el
                props = el.get("properties") or {}
                titulo = props.get("name") or props.get("nombre") or f"Elemento {n}"
                tipo, c = geom.get("type"), geom.get("coordinates")
                if tipo in ("Point", "MultiPoint"):
                    for p in ([c] if tipo == "Point" else c):
                        elev = p[2] if len(p) > 2 else props.get("elevacion", props.get("elevation"))
                        crudos.append((f"Elemento {n}", {"nombre": titulo, "latitud": p[1], "longitud": p[0], "elevacion": elev}))
                elif tipo in ("Polygon", "MultiPolygon"):
                    for pol in ([c] if tipo == "Polygon" else c):
                        poligonos.append((str(titulo), [[p[1], p[0]] for p in pol[0]]))
                else:
                    errores.append(f"Elemento {n}: geometría '{tipo}' no admitida")
        except (json.JSONDecodeError, AttributeError, TypeError, IndexError, KeyError):
            raise ValueError("El archivo GeoJSON no es válido")
    elif extension == "kml":
        texto = _texto(contenido)
        if "<!DOCTYPE" in texto or "<!ENTITY" in texto:
            raise ValueError("KML con declaraciones no permitidas")
        try:
            raiz = ET.fromstring(texto.encode("utf-8"))
        except ET.ParseError:
            raise ValueError("El archivo KML no es válido")
        local = lambda e: e.tag.rsplit("}", 1)[-1]
        marcas = [e for e in raiz.iter() if local(e) == "Placemark"]
        for n, marca in enumerate(marcas[:MAX_FILAS], start=1):
            titulo = next((e.text for e in marca if local(e) == "name" and e.text), f"Marca {n}")
            for geom in marca.iter():
                if local(geom) not in ("Point", "Polygon"):
                    continue
                coords = next((e.text for e in geom.iter() if local(e) == "coordinates"), "") or ""
                try:
                    lista = [[float(v) for v in t.split(",")] for t in coords.split()]
                    if local(geom) == "Point":
                        p = lista[0]
                        crudos.append((f"Marca {n}", {"nombre": titulo, "latitud": p[1], "longitud": p[0],
                                                      "elevacion": p[2] if len(p) > 2 else None}))
                    else:
                        poligonos.append((titulo, [[p[1], p[0]] for p in lista]))
                except (ValueError, IndexError):
                    errores.append(f"Marca {n}: coordenadas no válidas")
    else:
        raise ValueError("Formato no admitido. Usa .csv, .xlsx, .geojson o .kml")

    puntos = []
    for origen, d in crudos:
        try:
            lat, lon = float(d.get("latitud")), float(d.get("longitud"))
            elev = d.get("elevacion")
            elev = None if elev is None or str(elev).strip() == "" else float(elev)
            validar_coordenada(lat, lon)
            validar_elevacion(elev)
            puntos.append({"nombre": str(d.get("nombre") or "")[:120], "latitud": lat, "longitud": lon, "elevacion": elev})
        except (TypeError, ValueError) as e:
            errores.append(f"{origen}: {e if str(e) else 'coordenadas no válidas'}")
    return puntos, poligonos, errores


# ---------------------------------------------------------------- Modelos de elevación (RF-02)

def _rellenar_vacios(z: np.ndarray) -> np.ndarray:
    """Sustituye celdas sin dato por el promedio de sus vecinas, de forma iterativa."""
    z = z.copy()
    if np.isnan(z).all():
        raise ValueError("El modelo de elevación no contiene datos")
    for _ in range(z.shape[0] + z.shape[1]):
        vacios = np.isnan(z)
        if not vacios.any():
            return z
        ext = np.pad(z, 1, constant_values=np.nan)
        vecinos = np.stack([ext[:-2, 1:-1], ext[2:, 1:-1], ext[1:-1, :-2], ext[1:-1, 2:]])
        cuenta = (~np.isnan(vecinos)).sum(axis=0)
        suma = np.nansum(vecinos, axis=0)
        llenar = vacios & (cuenta > 0)
        z[llenar] = suma[llenar] / cuenta[llenar]
    return z


def _terminar_dem(z, lat_min, lat_max, lon_min, lon_max, formato):
    if z.ndim != 2 or min(z.shape) < 2:
        raise ValueError("El modelo de elevación necesita al menos 2 x 2 celdas")
    paso_f = max(1, int(np.ceil(z.shape[0] / MAX_LADO_DEM)))
    paso_c = max(1, int(np.ceil(z.shape[1] / MAX_LADO_DEM)))
    if paso_f > 1 or paso_c > 1:  # remuestreo conservando los extremos
        filas = np.linspace(0, z.shape[0] - 1, min(z.shape[0], MAX_LADO_DEM)).round().astype(int)
        cols = np.linspace(0, z.shape[1] - 1, min(z.shape[1], MAX_LADO_DEM)).round().astype(int)
        z = z[np.ix_(filas, cols)]
    z = _rellenar_vacios(z.astype(float))
    validar_coordenada(lat_min, lon_min)
    validar_coordenada(lat_max, lon_max)
    validar_elevacion(float(z.min()))
    validar_elevacion(float(z.max()))
    return {"z": z.astype(np.float32), "lat_min": float(lat_min), "lat_max": float(lat_max),
            "lon_min": float(lon_min), "lon_max": float(lon_max), "formato": formato}


def _dem_asc(contenido: bytes):
    lineas = _texto(contenido).split("\n")
    cab, i = {}, 0
    while i < len(lineas):
        partes = lineas[i].split()
        if len(partes) == 2 and partes[0][0].isalpha():
            cab[partes[0].lower()] = float(partes[1])
            i += 1
        else:
            break
    try:
        ncols, nrows, celda = int(cab["ncols"]), int(cab["nrows"]), cab["cellsize"]
        if ncols * nrows > 4_000_000:
            raise ValueError("El DEM es demasiado grande (máximo 4 millones de celdas)")
        x = cab.get("xllcenter", cab.get("xllcorner", 0) + celda / 2)
        y = cab.get("yllcenter", cab.get("yllcorner", 0) + celda / 2)
        z = np.array(" ".join(lineas[i:]).split(), dtype=float).reshape(nrows, ncols)
    except KeyError as e:
        raise ValueError(f"Falta {e} en la cabecera del archivo .asc")
    if "nodata_value" in cab:
        z[z == cab["nodata_value"]] = np.nan
    return _terminar_dem(z[::-1], y, y + celda * (nrows - 1), x, x + celda * (ncols - 1), "ASC")


def _dem_geotiff(contenido: bytes):
    try:
        img = Image.open(io.BytesIO(contenido))
        if img.width * img.height > 16_000_000:
            raise ValueError("El GeoTIFF es demasiado grande (máximo 16 millones de píxeles)")
        escala, ancla = img.tag_v2[33550], img.tag_v2[33922]
        z = np.array(img, dtype=float)
    except KeyError:
        raise ValueError("El TIFF no tiene georreferencia (ModelPixelScale / ModelTiepoint)")
    except ValueError:
        raise
    except Exception:
        raise ValueError("No se pudo leer el GeoTIFF (usa una sola banda de elevación)")
    nodata = img.tag_v2.get(42113)
    if nodata is not None:
        try:
            z[z == float(str(nodata).strip("\x00 "))] = np.nan
        except ValueError:
            pass
    sx, sy = float(escala[0]), float(escala[1])
    lon0 = ancla[3] + (0.5 - ancla[0]) * sx
    lat0 = ancla[4] - (0.5 - ancla[1]) * sy
    if not (-180 <= lon0 <= 180 and -90 <= lat0 <= 90):
        raise ValueError("El GeoTIFF debe estar en coordenadas geográficas (WGS84 / EPSG:4326)")
    return _terminar_dem(z[::-1], lat0 - sy * (z.shape[0] - 1), lat0, lon0, lon0 + sx * (z.shape[1] - 1), "GeoTIFF")


def _dem_hgt(nombre: str, contenido: bytes):
    m = re.search(r"([NS])(\d{2})([EW])(\d{3})", nombre.upper())
    lado = int(round((len(contenido) / 2) ** 0.5))
    if not m or lado * lado * 2 != len(contenido) or lado < 2:
        raise ValueError("Archivo .hgt no válido (nombre tipo N16W094.hgt)")
    lat = int(m[2]) * (1 if m[1] == "N" else -1)
    lon = int(m[4]) * (1 if m[3] == "E" else -1)
    z = np.frombuffer(contenido, dtype=">i2").reshape(lado, lado).astype(float)
    z[z == -32768] = np.nan
    return _terminar_dem(z[::-1], lat, lat + 1, lon, lon + 1, "SRTM HGT")


def malla_desde_puntos(lats, lons, elevs, lado: int = 60):
    """Genera una malla de elevación interpolando (IDW) puntos topográficos sueltos."""
    lats, lons, elevs = map(lambda a: np.asarray(a, float), (lats, lons, elevs))
    if len(elevs) < 3 or np.ptp(lats) == 0 or np.ptp(lons) == 0:
        raise ValueError("Se necesitan al menos 3 puntos con elevación, no alineados en un eje")
    gla = np.linspace(lats.min(), lats.max(), lado)
    glo = np.linspace(lons.min(), lons.max(), lado)
    malla_lon, malla_lat = np.meshgrid(glo, gla)
    lat0, lon0 = lats.mean(), lons.mean()
    xy = np.column_stack(a_km(lats, lons, lat0, lon0))
    destino = np.column_stack(a_km(malla_lat.ravel(), malla_lon.ravel(), lat0, lon0))
    trozos = [idw(xy, elevs, destino[i:i + 600], 2.0) for i in range(0, len(destino), 600)]
    return np.concatenate(trozos).reshape(lado, lado), gla, glo


def leer_dem(nombre: str, contenido: bytes) -> dict:
    extension = nombre.lower().rsplit(".", 1)[-1]
    if extension == "asc":
        return _dem_asc(contenido)
    if extension in ("tif", "tiff"):
        return _dem_geotiff(contenido)
    if extension == "hgt":
        return _dem_hgt(nombre, contenido)
    if extension in ("csv", "xyz", "xlsx", "txt"):
        puntos, _, errores = leer_geografia(nombre if extension != "xyz" else nombre + ".csv", contenido)
        puntos = [p for p in puntos if p["elevacion"] is not None]
        if len(puntos) > 5000:
            raise ValueError("Máximo 5000 puntos para generar un modelo desde CSV")
        z, gla, glo = malla_desde_puntos([p["latitud"] for p in puntos], [p["longitud"] for p in puntos],
                                         [p["elevacion"] for p in puntos])
        return _terminar_dem(z, gla[0], gla[-1], glo[0], glo[-1], "Puntos XYZ")
    raise ValueError("Formato de DEM no admitido. Usa .asc, .tif, .hgt o .csv")
