"""RF-03: estaciones de monitoreo."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Estacion, Medicion, Meteorologia
from ..security import requiere
from ..services import geometry
from ..services.units import grados_a_cardinal
from .common import filtrar_fechas, rango_fechas

router = APIRouter(prefix="/api/estaciones", tags=["Estaciones"])
admin = requiere("gestionar_estaciones")


class EstacionDatos(BaseModel):
    codigo: str = Field(min_length=2, max_length=20, pattern=r"^[A-Za-z0-9_-]+$")
    nombre: str = Field(min_length=2, max_length=120)
    descripcion: str = Field(default="", max_length=500)
    ubicacion: str = Field(default="", max_length=250)
    latitud: float = Field(allow_inf_nan=False)
    longitud: float = Field(allow_inf_nan=False)
    elevacion: float = Field(allow_inf_nan=False)
    activa: bool = True


class Estado(BaseModel):
    activa: bool


def estacion_dict(e: Estacion) -> dict:
    return {k: getattr(e, k) for k in ("id", "codigo", "nombre", "descripcion", "ubicacion",
                                       "latitud", "longitud", "elevacion", "activa")}


def _buscar(db: Session, estacion_id: int) -> Estacion:
    e = db.get(Estacion, estacion_id)
    if not e:
        raise HTTPException(404, "Estación no encontrada")
    return e


def _guardar(e: Estacion, d: EstacionDatos, db: Session):
    try:
        geometry.validar_coordenada(d.latitud, d.longitud)
        geometry.validar_elevacion(d.elevacion)
    except ValueError as err:
        raise HTTPException(400, str(err))
    codigo = d.codigo.upper()
    otra = db.scalar(select(Estacion).where(func.upper(Estacion.codigo) == codigo))
    if otra and otra.id != e.id:
        raise HTTPException(409, "Ya existe una estación con ese código")
    for k, v in d.model_dump().items():
        setattr(e, k, v)
    e.codigo = codigo
    db.add(e)
    db.commit()
    return estacion_dict(e)


@router.get("")
def listar(solo_activas: bool = False, _=Depends(requiere("ver_mapas")), db: Session = Depends(get_db)):
    q = select(Estacion).order_by(Estacion.codigo)
    if solo_activas:
        q = q.where(Estacion.activa.is_(True))
    return [estacion_dict(e) for e in db.scalars(q)]


@router.post("", status_code=201)
def crear(d: EstacionDatos, _=Depends(admin), db: Session = Depends(get_db)):
    return _guardar(Estacion(), d, db)


@router.put("/{estacion_id}")
def editar(estacion_id: int, d: EstacionDatos, _=Depends(admin), db: Session = Depends(get_db)):
    return _guardar(_buscar(db, estacion_id), d, db)


@router.patch("/{estacion_id}/estado")
def cambiar_estado(estacion_id: int, d: Estado, _=Depends(admin), db: Session = Depends(get_db)):
    e = _buscar(db, estacion_id)
    e.activa = d.activa
    db.commit()
    return estacion_dict(e)


@router.delete("/{estacion_id}")
def eliminar(estacion_id: int, _=Depends(admin), db: Session = Depends(get_db)):
    e = _buscar(db, estacion_id)
    tiene = (db.scalar(select(func.count()).select_from(Medicion).where(Medicion.estacion_id == e.id))
             or db.scalar(select(func.count()).select_from(Meteorologia).where(Meteorologia.estacion_id == e.id)))
    if tiene:
        raise HTTPException(409, "La estación tiene historial. Desactívala en lugar de eliminarla.")
    db.delete(e)
    db.commit()
    return {"mensaje": "Estación eliminada"}


@router.get("/{estacion_id}/historial")
def historial(estacion_id: int, desde: str | None = None, hasta: str | None = None,
              _=Depends(requiere("ver_datos")), db: Session = Depends(get_db)):
    e = _buscar(db, estacion_id)
    d, h = rango_fechas(desde, hasta)
    q = filtrar_fechas(select(Medicion).where(Medicion.estacion_id == e.id), Medicion.fecha_hora, d, h)
    mediciones = db.scalars(q.order_by(Medicion.fecha_hora.desc()).limit(2000)).all()
    q = filtrar_fechas(select(Meteorologia).where(Meteorologia.estacion_id == e.id), Meteorologia.fecha_hora, d, h)
    clima = db.scalars(q.order_by(Meteorologia.fecha_hora.desc()).limit(1000)).all()
    return {
        "estacion": estacion_dict(e),
        "mediciones": [{"fecha_hora": m.fecha_hora, "contaminante": m.contaminante, "valor": m.valor,
                        "unidad": m.unidad, "valor_ugm3": round(m.valor_ugm3, 2)} for m in mediciones],
        "meteorologia": [{"fecha_hora": c.fecha_hora, "temperatura": c.temperatura,
                          "viento_velocidad": c.viento_velocidad, "viento_direccion": c.viento_direccion,
                          "viento_cardinal": grados_a_cardinal(c.viento_direccion)} for c in clima],
    }
