"""RF-01 (información geográfica) y RF-02 (modelos tridimensionales del terreno)."""
import zlib

import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import ModeloElevacion, PuntoGeografico, Zona
from ..security import requiere
from ..services import geometry, importers
from .common import leer_archivo

router = APIRouter(prefix="/api", tags=["Geografía"])
ver = requiere("ver_mapas")
editar = requiere("gestionar_geografia")


class PuntoDatos(BaseModel):
    nombre: str = Field(default="", max_length=120)
    latitud: float = Field(allow_inf_nan=False)
    longitud: float = Field(allow_inf_nan=False)
    elevacion: float | None = Field(default=None, allow_inf_nan=False)
    zona_id: int | None = None


class ZonaDatos(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    descripcion: str = Field(default="", max_length=500)
    poligono: list[tuple[float, float]]


def punto_dict(p: PuntoGeografico) -> dict:
    return {k: getattr(p, k) for k in ("id", "nombre", "latitud", "longitud", "elevacion", "zona_id", "origen")}


def zona_dict(z: Zona) -> dict:
    return {"id": z.id, "nombre": z.nombre, "descripcion": z.descripcion, "poligono": z.poligono,
            "area_km2": round(geometry.area_km2(z.poligono), 3)}


def _validar_punto(d: PuntoDatos, db: Session):
    try:
        geometry.validar_coordenada(d.latitud, d.longitud)
        geometry.validar_elevacion(d.elevacion)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if d.zona_id is not None and not db.get(Zona, d.zona_id):
        raise HTTPException(400, "La zona indicada no existe")


# --- Puntos -------------------------------------------------------------

@router.get("/puntos")
def listar_puntos(zona_id: int | None = None, _=Depends(ver), db: Session = Depends(get_db)):
    q = select(PuntoGeografico).order_by(PuntoGeografico.id)
    if zona_id:
        q = q.where(PuntoGeografico.zona_id == zona_id)
    return [punto_dict(p) for p in db.scalars(q)]


@router.post("/puntos", status_code=201)
def crear_punto(d: PuntoDatos, _=Depends(editar), db: Session = Depends(get_db)):
    _validar_punto(d, db)
    p = PuntoGeografico(**d.model_dump())
    db.add(p)
    db.commit()
    return punto_dict(p)


@router.put("/puntos/{punto_id}")
def editar_punto(punto_id: int, d: PuntoDatos, _=Depends(editar), db: Session = Depends(get_db)):
    p = db.get(PuntoGeografico, punto_id)
    if not p:
        raise HTTPException(404, "Punto no encontrado")
    _validar_punto(d, db)
    for k, v in d.model_dump().items():
        setattr(p, k, v)
    db.commit()
    return punto_dict(p)


@router.delete("/puntos/{punto_id}")
def borrar_punto(punto_id: int, _=Depends(editar), db: Session = Depends(get_db)):
    p = db.get(PuntoGeografico, punto_id)
    if not p:
        raise HTTPException(404, "Punto no encontrado")
    db.delete(p)
    db.commit()
    return {"mensaje": "Punto eliminado"}


@router.delete("/puntos")
def borrar_puntos(ids: list[int] = Query(...), _=Depends(editar), db: Session = Depends(get_db)):
    r = db.execute(delete(PuntoGeografico).where(PuntoGeografico.id.in_(ids)))
    db.commit()
    return {"eliminados": r.rowcount}


@router.post("/puntos/importar")
async def importar(archivo: UploadFile = File(...), zona_id: int | None = None,
                   _=Depends(editar), db: Session = Depends(get_db)):
    contenido = await leer_archivo(archivo)
    try:
        puntos, poligonos, errores = importers.leer_geografia(archivo.filename or "", contenido)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if zona_id is not None and not db.get(Zona, zona_id):
        raise HTTPException(400, "La zona indicada no existe")
    extension = (archivo.filename or "").lower().rsplit(".", 1)[-1]
    for p in puntos:
        db.add(PuntoGeografico(**p, zona_id=zona_id, origen=extension[:30]))
    zonas = 0
    nombres = set(db.scalars(select(Zona.nombre)))
    for nombre, vertices in poligonos:
        try:
            limpios = geometry.validar_poligono(vertices)
        except ValueError as e:
            errores.append(f"Polígono '{nombre}': {e}")
            continue
        final, n = nombre[:110], 2
        while final in nombres:
            final, n = f"{nombre[:110]} ({n})", n + 1
        nombres.add(final)
        db.add(Zona(nombre=final, poligono=limpios, descripcion=f"Importada de {extension.upper()}"))
        zonas += 1
    db.commit()
    return {"puntos": len(puntos), "zonas": zonas, "errores": errores[:100], "total_errores": len(errores)}


# --- Zonas (polígonos) --------------------------------------------------

@router.get("/zonas")
def listar_zonas(_=Depends(ver), db: Session = Depends(get_db)):
    return [zona_dict(z) for z in db.scalars(select(Zona).order_by(Zona.nombre))]


def _guardar_zona(z: Zona, d: ZonaDatos, db: Session):
    try:
        z.poligono = geometry.validar_poligono(d.poligono)
    except ValueError as e:
        raise HTTPException(400, str(e))
    otra = db.scalar(select(Zona).where(Zona.nombre == d.nombre.strip()))
    if otra and otra.id != z.id:
        raise HTTPException(409, "Ya existe una zona con ese nombre")
    z.nombre, z.descripcion = d.nombre.strip(), d.descripcion
    db.add(z)
    db.commit()
    return zona_dict(z)


@router.post("/zonas", status_code=201)
def crear_zona(d: ZonaDatos, _=Depends(editar), db: Session = Depends(get_db)):
    return _guardar_zona(Zona(), d, db)


@router.put("/zonas/{zona_id}")
def editar_zona(zona_id: int, d: ZonaDatos, _=Depends(editar), db: Session = Depends(get_db)):
    z = db.get(Zona, zona_id)
    if not z:
        raise HTTPException(404, "Zona no encontrada")
    return _guardar_zona(z, d, db)


@router.delete("/zonas/{zona_id}")
def borrar_zona(zona_id: int, _=Depends(editar), db: Session = Depends(get_db)):
    z = db.get(Zona, zona_id)
    if not z:
        raise HTTPException(404, "Zona no encontrada")
    db.delete(z)
    db.commit()
    return {"mensaje": "Zona eliminada"}


# --- Modelos de elevación -----------------------------------------------

def dem_info(m: ModeloElevacion) -> dict:
    return {k: getattr(m, k) for k in ("id", "nombre", "formato", "filas", "columnas",
                                       "lat_min", "lat_max", "lon_min", "lon_max", "creado_en")}


def dem_matriz(m: ModeloElevacion):
    z = np.frombuffer(zlib.decompress(m.datos), dtype=np.float32).reshape(m.filas, m.columnas).astype(float)
    return z, np.linspace(m.lat_min, m.lat_max, m.filas), np.linspace(m.lon_min, m.lon_max, m.columnas)


def guardar_dem(db: Session, nombre: str, r: dict) -> ModeloElevacion:
    z = r["z"]
    m = ModeloElevacion(nombre=nombre[:120], formato=r["formato"], filas=z.shape[0], columnas=z.shape[1],
                        lat_min=r["lat_min"], lat_max=r["lat_max"], lon_min=r["lon_min"], lon_max=r["lon_max"],
                        datos=zlib.compress(z.tobytes()))
    db.add(m)
    db.commit()
    return m


@router.get("/dem")
def listar_dem(_=Depends(ver), db: Session = Depends(get_db)):
    return [dem_info(m) for m in db.scalars(select(ModeloElevacion).order_by(ModeloElevacion.id))]


@router.post("/dem", status_code=201)
async def importar_dem(archivo: UploadFile = File(...), nombre: str = "",
                       _=Depends(editar), db: Session = Depends(get_db)):
    contenido = await leer_archivo(archivo)
    try:
        resultado = importers.leer_dem(archivo.filename or "", contenido)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return dem_info(guardar_dem(db, nombre.strip() or archivo.filename or "DEM", resultado))


@router.delete("/dem/{dem_id}")
def borrar_dem(dem_id: int, _=Depends(editar), db: Session = Depends(get_db)):
    m = db.get(ModeloElevacion, dem_id)
    if not m:
        raise HTTPException(404, "Modelo no encontrado")
    db.delete(m)
    db.commit()
    return {"mensaje": "Modelo eliminado"}
