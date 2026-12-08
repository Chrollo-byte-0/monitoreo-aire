from datetime import datetime, time

from fastapi import HTTPException, UploadFile

from ..config import MAX_ARCHIVO_MB


async def leer_archivo(archivo: UploadFile) -> bytes:
    contenido = await archivo.read(MAX_ARCHIVO_MB * 1024 * 1024 + 1)
    if len(contenido) > MAX_ARCHIVO_MB * 1024 * 1024:
        raise HTTPException(413, f"El archivo supera {MAX_ARCHIVO_MB} MB")
    if not contenido:
        raise HTTPException(400, "El archivo está vacío")
    return contenido


def rango_fechas(desde: str | None, hasta: str | None) -> tuple[datetime | None, datetime | None]:
    """Convierte los filtros de fecha. Un 'hasta' sin hora incluye todo ese día."""
    def convertir(texto, fin):
        if not texto:
            return None
        try:
            valor = datetime.fromisoformat(texto)
        except ValueError:
            raise HTTPException(400, f"Fecha no válida: {texto}")
        if fin and len(texto) == 10:
            valor = datetime.combine(valor.date(), time(23, 59, 59))
        return valor.replace(tzinfo=None)
    d, h = convertir(desde, False), convertir(hasta, True)
    if d and h and d > h:
        raise HTTPException(400, "La fecha inicial es posterior a la final")
    return d, h


def filtrar_fechas(consulta, columna, desde, hasta):
    if desde:
        consulta = consulta.where(columna >= desde)
    if hasta:
        consulta = consulta.where(columna <= hasta)
    return consulta
