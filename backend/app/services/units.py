"""Conversión de unidades de contaminantes y de viento."""
import math

VOLUMEN_MOLAR = 24.45  # L/mol a 25 °C y 1 atm
_ALIAS = {"ug/m3": "µg/m³", "ug/m³": "µg/m³", "µg/m3": "µg/m³", "µg/m³": "µg/m³", "μg/m³": "µg/m³", "μg/m3": "µg/m³",
          "mg/m3": "mg/m³", "mg/m³": "mg/m³", "ppm": "ppm", "ppb": "ppb"}
UNIDADES = ["µg/m³", "mg/m³", "ppm", "ppb"]


def normalizar_unidad(unidad: str) -> str:
    limpia = _ALIAS.get(str(unidad or "").strip().lower()) or _ALIAS.get(str(unidad or "").strip())
    if not limpia:
        raise ValueError(f"Unidad no reconocida: '{unidad}'. Usa µg/m³, mg/m³, ppm o ppb")
    return limpia


def a_ugm3(valor: float, unidad: str, masa_molar: float | None) -> float:
    """µg/m³ = ppm × masa molar × 1000 / 24.45"""
    if unidad == "µg/m³":
        return valor
    if unidad == "mg/m³":
        return valor * 1000
    if masa_molar is None:
        raise ValueError("Las partículas (PM) solo se registran en µg/m³ o mg/m³")
    ppm = valor / 1000 if unidad == "ppb" else valor
    return ppm * masa_molar * 1000 / VOLUMEN_MOLAR


def numero(texto, campo: str = "valor") -> float:
    """Convierte a número y rechaza textos, vacíos, NaN e infinitos."""
    if isinstance(texto, bool) or texto is None or str(texto).strip() == "":
        raise ValueError(f"Falta el campo '{campo}'")
    try:
        v = float(str(texto).strip())
    except ValueError:
        raise ValueError(f"'{campo}' debe ser numérico (se recibió '{texto}')")
    if not math.isfinite(v):
        raise ValueError(f"'{campo}' debe ser un número finito")
    return v


CARDINALES = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSO", "SO", "OSO", "O", "ONO", "NO", "NNO"]
_GRADOS = {c: i * 22.5 for i, c in enumerate(CARDINALES)}
_GRADOS.update({c.replace("O", "W"): g for c, g in list(_GRADOS.items())})


def direccion_a_grados(valor) -> float | None:
    """Acepta grados (0-360) o puntos cardinales (N, NE, O/W, ...)."""
    if valor is None or str(valor).strip() == "":
        return None
    texto = str(valor).strip().upper()
    if texto in _GRADOS:
        return _GRADOS[texto]
    grados = numero(texto, "dirección del viento")
    if not 0 <= grados <= 360:
        raise ValueError("La dirección del viento debe estar entre 0 y 360 grados")
    return grados % 360


def grados_a_cardinal(grados: float | None) -> str:
    return "" if grados is None else CARDINALES[int((grados + 11.25) // 22.5) % 16]


def viento_a_ms(valor: float, unidad: str) -> float:
    u = str(unidad or "m/s").strip().lower()
    if u in ("m/s", "ms"):
        return valor
    if u in ("km/h", "kmh"):
        return valor / 3.6
    raise ValueError("La velocidad del viento se indica en m/s o km/h")
