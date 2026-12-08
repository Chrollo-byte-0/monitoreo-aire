"""RF-06 mapas de contaminación, RF-07 zonas críticas y RF-02 vista 3D."""
from typing import Literal

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Contaminante, Estacion, ModeloElevacion, PuntoGeografico, Zona
from ..security import requiere
from ..services import geometry, importers, render, surface
from .common import rango_fechas
from .geo import dem_matriz

router = APIRouter(prefix="/api", tags=["Mapas y terreno"])

Metodo = Literal["idw", "kriging"]
Agregacion = Literal["promedio", "maximo", "ultimo"]


class Parametros:
    def __init__(self, contaminante: str, desde: str | None = None, hasta: str | None = None,
                 metodo: Metodo = "idw", potencia: float = Query(2.0, ge=0.5, le=6),
                 agregacion: Agregacion = "promedio", zona_id: int | None = None,
                 resolucion: int = Query(70, ge=20, le=150), umbral: int = Query(1, ge=1, le=3)):
        self.__dict__.update({k: v for k, v in locals().items() if k != "self"})

    def mapa(self, db: Session) -> dict:
        c = db.get(Contaminante, self.contaminante)
        if not c:
            raise HTTPException(404, "Contaminante no encontrado")
        zona = None
        if self.zona_id:
            zona = db.get(Zona, self.zona_id)
            if not zona:
                raise HTTPException(404, "Zona no encontrada")
        desde, hasta = rango_fechas(self.desde, self.hasta)
        try:
            return surface.generar(db, c, desde, hasta, self.metodo, self.potencia, self.agregacion,
                                   zona, self.resolucion, self.umbral)
        except ValueError as e:
            raise HTTPException(422, str(e))


@router.get("/mapas/interpolacion")
def interpolacion(p: Parametros = Depends(), _=Depends(requiere("ver_mapas")), db: Session = Depends(get_db)):
    return p.mapa(db)


@router.get("/mapas/exportar")
def exportar(formato: Literal["png", "pdf"] = "png", escala: Literal["continua", "niveles"] = "continua",
             p: Parametros = Depends(), _=Depends(requiere("analizar")), db: Session = Depends(get_db)):
    p.resolucion = max(p.resolucion, 140)  # más detalle para imprimir
    m = p.mapa(db)
    contenido = (render.mapa_pdf if formato == "pdf" else render.mapa_png)(m, escala)
    nombre = f"mapa_{p.contaminante.replace('.', '')}.{formato}"
    return Response(contenido, media_type="application/pdf" if formato == "pdf" else "image/png",
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


@router.get("/terreno")
def terreno(dem_id: int | None = None, zona_id: int | None = None, contaminante: str | None = None,
            desde: str | None = None, hasta: str | None = None, metodo: Metodo = "idw",
            potencia: float = Query(2.0, ge=0.5, le=6), agregacion: Agregacion = "promedio",
            _=Depends(requiere("ver_mapas")), db: Session = Depends(get_db)):
    """Malla de elevación z = h(lat, lon), con estaciones y (opcional) contaminación superpuesta."""
    if dem_id:
        m = db.get(ModeloElevacion, dem_id)
        if not m:
            raise HTTPException(404, "Modelo de elevación no encontrado")
        z, lats, lons = dem_matriz(m)
        if z.shape[0] > 120 or z.shape[1] > 120:
            f = np.linspace(0, z.shape[0] - 1, min(z.shape[0], 120)).round().astype(int)
            c_ = np.linspace(0, z.shape[1] - 1, min(z.shape[1], 120)).round().astype(int)
            z, lats, lons = z[np.ix_(f, c_)], lats[f], lons[c_]
        origen = f"Modelo de elevación: {m.nombre} ({m.formato})"
    else:
        q = select(PuntoGeografico).where(PuntoGeografico.elevacion.is_not(None))
        if zona_id:
            q = q.where(PuntoGeografico.zona_id == zona_id)
        puntos = db.scalars(q.limit(5000)).all()
        try:
            z, lats, lons = importers.malla_desde_puntos(
                [p.latitud for p in puntos], [p.longitud for p in puntos], [p.elevacion for p in puntos])
        except ValueError as e:
            raise HTTPException(422, str(e))
        origen = f"Generado por interpolación IDW de {len(puntos)} puntos topográficos"

    malla_lon, malla_lat = np.meshgrid(lons, lats)
    estaciones = []
    for e in db.scalars(select(Estacion).where(Estacion.activa.is_(True)).order_by(Estacion.codigo)):
        if lats[0] <= e.latitud <= lats[-1] and lons[0] <= e.longitud <= lons[-1]:
            f = int(np.abs(lats - e.latitud).argmin())
            c_ = int(np.abs(lons - e.longitud).argmin())
            estaciones.append({"codigo": e.codigo, "nombre": e.nombre, "latitud": e.latitud,
                               "longitud": e.longitud, "elevacion": e.elevacion, "terreno": float(z[f, c_])})
    # pendiente = |∇h|, con distancias en metros
    dy = (lats[1] - lats[0]) * geometry.KM_POR_GRADO_LAT * 1000
    dx = (lons[1] - lons[0]) * geometry.KM_POR_GRADO_LON * 1000 * np.cos(np.radians(lats.mean()))
    dh_dy, dh_dx = np.gradient(z, dy, dx)
    pendiente = np.hypot(dh_dx, dh_dy) * 100
    salida = {
        "origen": origen, "latitudes": lats.tolist(), "longitudes": lons.tolist(),
        "elevaciones": np.round(z, 2).tolist(), "estaciones": estaciones,
        "estadisticas": {"minima": float(z.min()), "maxima": float(z.max()), "media": float(z.mean()),
                         "pendiente_media": float(pendiente.mean()), "pendiente_maxima": float(pendiente.max())},
        "contaminacion": None,
    }
    if contaminante:
        c = db.get(Contaminante, contaminante)
        if not c:
            raise HTTPException(404, "Contaminante no encontrado")
        d, h = rango_fechas(desde, hasta)
        datos = surface.valores_por_estacion(db, c.codigo, d, h, agregacion)
        if len(datos) < 3:
            raise HTTPException(422, "Se necesitan mediciones en al menos 3 estaciones para superponer el mapa")
        valores = surface.estimar_en(datos, malla_lat, malla_lon, metodo, potencia)[0]
        salida["contaminacion"] = {"codigo": c.codigo, "nombre": c.nombre, "valores": np.round(valores, 3).tolist(),
                                   "escala": surface.COLORES_CONTINUOS,
                                   "estaciones": {x["codigo"]: round(x["valor"], 2) for x in datos}}
    return salida
