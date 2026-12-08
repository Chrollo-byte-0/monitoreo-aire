"""RF-05: variables meteorológicas."""
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Estacion, Meteorologia, Usuario
from ..security import requiere
from ..services import importers, units
from .common import filtrar_fechas, leer_archivo, rango_fechas

router = APIRouter(prefix="/api/meteorologia", tags=["Meteorología"])
ver = requiere("ver_datos")
registrar = requiere("registrar_datos")

ALIAS = {
    "estacion": ("codigo", "codigo_estacion"),
    "fecha_hora": ("fecha", "fecha_y_hora"),
    "temperatura": ("temperatura_c", "temp"),
    "viento_velocidad": ("velocidad", "velocidad_viento", "viento"),
    "viento_unidad": ("unidad_viento", "unidad_velocidad"),
    "viento_direccion": ("direccion", "direccion_viento"),
}


class MeteoDatos(BaseModel):
    estacion_id: int
    fecha_hora: datetime
    temperatura: float | str | None = None
    viento_velocidad: float | str | None = None
    viento_unidad: str = "m/s"
    viento_direccion: float | str | None = None


def meteo_dict(m: Meteorologia) -> dict:
    return {"id": m.id, "estacion_id": m.estacion_id, "estacion": m.estacion.codigo, "fecha_hora": m.fecha_hora,
            "temperatura": m.temperatura,
            "viento_velocidad": None if m.viento_velocidad is None else round(m.viento_velocidad, 2),
            "viento_direccion": m.viento_direccion,
            "viento_cardinal": units.grados_a_cardinal(m.viento_direccion),
            "registrado_por": m.registrado_por}


def validar(temperatura, velocidad, unidad, direccion, fecha: datetime):
    vacio = lambda x: x is None or str(x).strip() == ""
    t = None if vacio(temperatura) else units.numero(temperatura, "temperatura")
    if t is not None and not -60 <= t <= 60:
        raise ValueError("La temperatura debe estar entre -60 y 60 °C")
    v = None if vacio(velocidad) else units.viento_a_ms(units.numero(velocidad, "velocidad del viento"), unidad)
    if v is not None and not 0 <= v <= 120:
        raise ValueError("La velocidad del viento debe estar entre 0 y 120 m/s")
    d = units.direccion_a_grados(direccion)
    if t is None and v is None and d is None:
        raise ValueError("Captura al menos una variable meteorológica")
    if fecha > datetime.now().replace(hour=23, minute=59, second=59):
        raise ValueError("La fecha de la observación no puede ser futura")
    return t, v, d


def _aplicar(m: Meteorologia, x: MeteoDatos, db: Session):
    e = db.get(Estacion, x.estacion_id)
    if not e:
        raise HTTPException(400, "La estación no existe")
    if not e.activa and m.id is None:
        raise HTTPException(400, "La estación está desactivada")
    fecha = x.fecha_hora.replace(tzinfo=None, microsecond=0)
    try:
        t, v, d = validar(x.temperatura, x.viento_velocidad, x.viento_unidad, x.viento_direccion, fecha)
    except ValueError as err:
        raise HTTPException(400, str(err))
    otra = db.scalar(select(Meteorologia).where(Meteorologia.estacion_id == e.id, Meteorologia.fecha_hora == fecha))
    if otra and otra.id != m.id:
        raise HTTPException(409, "Ya existe una observación para esa estación y hora")
    m.estacion_id, m.fecha_hora, m.estacion = e.id, fecha, e
    m.temperatura, m.viento_velocidad, m.viento_direccion = t, v, d


@router.get("")
def listar(estacion_id: int | None = None, desde: str | None = None, hasta: str | None = None,
           pagina: int = Query(1, ge=1), tamano: int = Query(50, ge=1, le=1000),
           _=Depends(ver), db: Session = Depends(get_db)):
    d, h = rango_fechas(desde, hasta)
    q = select(Meteorologia)
    if estacion_id:
        q = q.where(Meteorologia.estacion_id == estacion_id)
    q = filtrar_fechas(q, Meteorologia.fecha_hora, d, h)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    filas = db.scalars(q.order_by(Meteorologia.fecha_hora.desc(), Meteorologia.id.desc())
                       .offset((pagina - 1) * tamano).limit(tamano))
    return {"total": total, "pagina": pagina, "tamano": tamano, "filas": [meteo_dict(m) for m in filas]}


@router.post("", status_code=201)
def crear(x: MeteoDatos, u: Usuario = Depends(registrar), db: Session = Depends(get_db)):
    m = Meteorologia(registrado_por=u.usuario)
    _aplicar(m, x, db)
    db.add(m)
    db.commit()
    return meteo_dict(m)


@router.put("/{meteo_id}")
def corregir(meteo_id: int, x: MeteoDatos, u: Usuario = Depends(registrar), db: Session = Depends(get_db)):
    m = db.get(Meteorologia, meteo_id)
    if not m:
        raise HTTPException(404, "Observación no encontrada")
    _aplicar(m, x, db)
    m.modificado_en, m.registrado_por = datetime.now().replace(microsecond=0), u.usuario
    db.commit()
    return meteo_dict(m)


@router.delete("/{meteo_id}")
def eliminar(meteo_id: int, _=Depends(registrar), db: Session = Depends(get_db)):
    m = db.get(Meteorologia, meteo_id)
    if not m:
        raise HTTPException(404, "Observación no encontrada")
    db.delete(m)
    db.commit()
    return {"mensaje": "Observación eliminada"}


def importar_filas(db: Session, filas, usuario: str) -> dict:
    estaciones = {e.codigo.upper(): e for e in db.scalars(select(Estacion))}
    existentes = {tuple(r) for r in db.execute(select(Meteorologia.estacion_id, Meteorologia.fecha_hora))}
    nuevas, errores = 0, []
    for n, d in filas:
        try:
            e = estaciones.get(str(d.get("estacion") or "").strip().upper())
            if not e or not e.activa:
                raise ValueError(f"estación desconocida o desactivada '{d.get('estacion')}'")
            fecha = importers.leer_fecha(d.get("fecha_hora"))
            t, v, g = validar(d.get("temperatura"), d.get("viento_velocidad"), d.get("viento_unidad") or "m/s",
                              d.get("viento_direccion"), fecha)
            if (e.id, fecha) in existentes:
                raise ValueError("ya existe esa observación (no se duplicó)")
            existentes.add((e.id, fecha))
            db.add(Meteorologia(estacion_id=e.id, fecha_hora=fecha, temperatura=t, viento_velocidad=v,
                                viento_direccion=g, registrado_por=usuario))
            nuevas += 1
        except ValueError as err:
            errores.append(f"Fila {n}: {err}")
    db.commit()
    return {"importadas": nuevas, "errores": errores[:100], "total_errores": len(errores)}


@router.post("/importar")
async def importar(archivo: UploadFile = File(...), u: Usuario = Depends(registrar), db: Session = Depends(get_db)):
    contenido = await leer_archivo(archivo)
    try:
        filas = importers.leer_tabla(archivo.filename or "", contenido, ALIAS)
    except ValueError as e:
        raise HTTPException(400, str(e))
    faltan = {"estacion", "fecha_hora"} - set(filas[0][1] if filas else {})
    if faltan:
        raise HTTPException(400, "Faltan columnas: " + ", ".join(sorted(faltan)))
    return importar_filas(db, filas, u.usuario)
