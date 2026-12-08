"""RF-04: concentraciones de contaminantes."""
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Contaminante, Estacion, Medicion, Usuario
from ..security import requiere
from ..services import importers, units
from .common import filtrar_fechas, leer_archivo, rango_fechas

router = APIRouter(prefix="/api/mediciones", tags=["Mediciones"])
ver = requiere("ver_datos")
registrar = requiere("registrar_datos")

ALIAS = {
    "estacion": ("codigo", "codigo_estacion", "station"),
    "contaminante": ("parametro", "pollutant"),
    "fecha_hora": ("fecha", "fecha_y_hora", "datetime"),
    "valor": ("concentracion", "value"),
    "unidad": ("unidades", "unit"),
}


class MedicionDatos(BaseModel):
    estacion_id: int
    contaminante: str
    fecha_hora: datetime
    valor: float | str  # se valida a mano para dar un mensaje claro
    unidad: str = "µg/m³"


def medicion_dict(m: Medicion) -> dict:
    return {"id": m.id, "estacion_id": m.estacion_id, "estacion": m.estacion.codigo,
            "contaminante": m.contaminante, "fecha_hora": m.fecha_hora, "valor": m.valor, "unidad": m.unidad,
            "valor_ugm3": round(m.valor_ugm3, 3), "registrado_por": m.registrado_por,
            "modificado_en": m.modificado_en}


def validar(c: Contaminante, valor, unidad: str, fecha: datetime) -> tuple[float, str, float]:
    """RF-04.6 y RF-04.10: unidad correcta, valor numérico y dentro del rango configurado."""
    v = units.numero(valor)
    u = units.normalizar_unidad(unidad)
    base = units.a_ugm3(v, u, c.masa_molar)
    if not c.minimo <= base <= c.maximo:
        raise ValueError(f"{c.codigo}: {v:g} {u} equivale a {base:,.1f} µg/m³, fuera del rango permitido "
                         f"({c.minimo:g} a {c.maximo:g} µg/m³)")
    if fecha > datetime.now().replace(hour=23, minute=59, second=59):
        raise ValueError("La fecha de la medición no puede ser futura")
    return v, u, base


def _repetida(db, estacion_id, contaminante, fecha, excepto: int | None = None):
    m = db.scalar(select(Medicion).where(Medicion.estacion_id == estacion_id,
                                         Medicion.contaminante == contaminante, Medicion.fecha_hora == fecha))
    return m is not None and m.id != excepto


def _aplicar(m: Medicion, d: MedicionDatos, db: Session):
    estacion = db.get(Estacion, d.estacion_id)
    if not estacion:
        raise HTTPException(400, "La estación no existe")
    if not estacion.activa and m.id is None:
        raise HTTPException(400, "La estación está desactivada")
    c = db.get(Contaminante, d.contaminante)
    if not c:
        raise HTTPException(400, "Contaminante no reconocido")
    fecha = d.fecha_hora.replace(tzinfo=None, microsecond=0)
    try:
        v, u, base = validar(c, d.valor, d.unidad, fecha)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if _repetida(db, estacion.id, c.codigo, fecha, m.id):
        raise HTTPException(409, "Ya existe una medición de ese contaminante en esa estación y hora")
    m.estacion_id, m.contaminante, m.fecha_hora = estacion.id, c.codigo, fecha
    m.valor, m.unidad, m.valor_ugm3 = v, u, base
    m.estacion = estacion


def _consulta(estacion_id, contaminante, desde, hasta):
    d, h = rango_fechas(desde, hasta)
    q = select(Medicion)
    if estacion_id:
        q = q.where(Medicion.estacion_id == estacion_id)
    if contaminante:
        q = q.where(Medicion.contaminante == contaminante)
    return filtrar_fechas(q, Medicion.fecha_hora, d, h)


@router.get("")
def listar(estacion_id: int | None = None, contaminante: str | None = None,
           desde: str | None = None, hasta: str | None = None,
           pagina: int = Query(1, ge=1), tamano: int = Query(50, ge=1, le=500),
           _=Depends(ver), db: Session = Depends(get_db)):
    q = _consulta(estacion_id, contaminante, desde, hasta)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    filas = db.scalars(q.order_by(Medicion.fecha_hora.desc(), Medicion.id.desc())
                       .offset((pagina - 1) * tamano).limit(tamano))
    return {"total": total, "pagina": pagina, "tamano": tamano, "filas": [medicion_dict(m) for m in filas]}


@router.post("", status_code=201)
def crear(d: MedicionDatos, u: Usuario = Depends(registrar), db: Session = Depends(get_db)):
    m = Medicion(registrado_por=u.usuario)
    _aplicar(m, d, db)
    db.add(m)
    db.commit()
    return medicion_dict(m)


@router.put("/{medicion_id}")
def corregir(medicion_id: int, d: MedicionDatos, u: Usuario = Depends(registrar), db: Session = Depends(get_db)):
    m = db.get(Medicion, medicion_id)
    if not m:
        raise HTTPException(404, "Medición no encontrada")
    _aplicar(m, d, db)
    m.modificado_en, m.registrado_por = datetime.now().replace(microsecond=0), u.usuario
    db.commit()
    return medicion_dict(m)


@router.delete("/{medicion_id}")
def eliminar(medicion_id: int, _=Depends(registrar), db: Session = Depends(get_db)):
    m = db.get(Medicion, medicion_id)
    if not m:
        raise HTTPException(404, "Medición no encontrada")
    db.delete(m)
    db.commit()
    return {"mensaje": "Medición eliminada"}


def importar_filas(db: Session, filas, usuario: str) -> dict:
    estaciones = {e.codigo.upper(): e for e in db.scalars(select(Estacion))}
    catalogo = {c.codigo.upper(): c for c in db.scalars(select(Contaminante))}
    existentes = {tuple(r) for r in db.execute(
        select(Medicion.estacion_id, Medicion.contaminante, Medicion.fecha_hora))}
    nuevas, errores = 0, []
    for n, d in filas:
        try:
            e = estaciones.get(str(d.get("estacion") or "").strip().upper())
            if not e:
                raise ValueError(f"estación desconocida '{d.get('estacion')}'")
            if not e.activa:
                raise ValueError(f"la estación {e.codigo} está desactivada")
            texto = str(d.get("contaminante") or "").strip().upper().replace("₂", "2").replace("₃", "3")
            c = catalogo.get(texto) or catalogo.get(texto.replace(",", "."))
            if not c:
                raise ValueError(f"contaminante desconocido '{d.get('contaminante')}'")
            fecha = importers.leer_fecha(d.get("fecha_hora"))
            v, u, base = validar(c, d.get("valor"), d.get("unidad") or "µg/m³", fecha)
            if (e.id, c.codigo, fecha) in existentes:
                raise ValueError("ya existe esa medición (no se duplicó)")
            existentes.add((e.id, c.codigo, fecha))
            db.add(Medicion(estacion_id=e.id, contaminante=c.codigo, fecha_hora=fecha, valor=v,
                            unidad=u, valor_ugm3=base, registrado_por=usuario))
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
    faltan = {"estacion", "contaminante", "fecha_hora", "valor"} - set(filas[0][1] if filas else {})
    if faltan:
        raise HTTPException(400, "Faltan columnas: " + ", ".join(sorted(faltan)))
    return importar_filas(db, filas, u.usuario)
