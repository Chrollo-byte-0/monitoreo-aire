"""RF-09 reportes por contaminante y por estación; RF-07.7 reporte de zonas de mayor concentración."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Contaminante, Estacion, Medicion, Meteorologia
from ..security import requiere
from ..services import documents, surface
from ..services.units import grados_a_cardinal
from .analysis import estadisticas_por_estacion, resumen
from .common import filtrar_fechas, rango_fechas
from .maps import Parametros

router = APIRouter(prefix="/api/reportes", tags=["Reportes"])
ver = requiere("ver_reportes")
Formato = Literal["pdf", "xlsx"]
LIMITE = 20000


def _responder(formato: str, nombre: str, titulo: str, subtitulos: list, secciones: list) -> Response:
    if formato == "pdf":
        contenido, tipo = documents.pdf(titulo, subtitulos, secciones), "application/pdf"
    else:
        contenido = documents.excel(titulo, subtitulos, secciones)
        tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(contenido, media_type=tipo,
                    headers={"Content-Disposition": f'attachment; filename="{nombre}.{formato}"'})


def _periodo(d, h) -> str:
    return f"Periodo: {d:%Y-%m-%d %H:%M}" if d and not h else (
        f"Periodo: {d.strftime('%Y-%m-%d %H:%M') if d else 'inicio'} a {h.strftime('%Y-%m-%d %H:%M') if h else 'hoy'}")


@router.get("/contaminante")
def por_contaminante(contaminante: str, desde: str | None = None, hasta: str | None = None,
                     formato: Formato = "pdf", _=Depends(ver), db: Session = Depends(get_db)):
    c = db.get(Contaminante, contaminante)
    if not c:
        raise HTTPException(404, "Contaminante no encontrado")
    d, h = rango_fechas(desde, hasta)
    filas = estadisticas_por_estacion(db, c.codigo, d, h)
    q = filtrar_fechas(select(Medicion).where(Medicion.contaminante == c.codigo), Medicion.fecha_hora, d, h)
    detalle = db.scalars(q.order_by(Medicion.fecha_hora.desc()).limit(LIMITE)).all()
    secciones = [
        {"titulo": "Resumen por estación", "columnas": ["Estación", "Nombre", "Registros", "Promedio µg/m³",
                                                         "Máximo µg/m³", "Mínimo µg/m³", "Nivel del máximo"],
         "filas": [[f["codigo"], f["nombre"], f["n"], f["promedio"], f["maximo"], f["minimo"],
                    surface.NIVELES[surface.nivel(f["maximo"], c)]] for f in filas]},
        {"titulo": "Mediciones", "columnas": ["Fecha y hora", "Estación", "Valor capturado", "Unidad", "µg/m³", "Nivel"],
         "filas": [[m.fecha_hora, m.estacion.codigo, m.valor, m.unidad, m.valor_ugm3,
                    surface.NIVELES[surface.nivel(m.valor_ugm3, c)]] for m in detalle]},
    ]
    umbrales = (f"Umbrales (µg/m³): moderado ≥ {c.umbral_moderado:g}, malo ≥ {c.umbral_malo:g}, "
                f"muy malo ≥ {c.umbral_muy_malo:g}")
    return _responder(formato, f"reporte_{c.codigo.replace('.', '')}", f"Reporte de concentraciones: {c.nombre}",
                      [_periodo(d, h), umbrales], secciones)


@router.get("/estacion")
def por_estacion(estacion_id: int, desde: str | None = None, hasta: str | None = None,
                 formato: Formato = "pdf", _=Depends(ver), db: Session = Depends(get_db)):
    e = db.get(Estacion, estacion_id)
    if not e:
        raise HTTPException(404, "Estación no encontrada")
    d, h = rango_fechas(desde, hasta)
    q = filtrar_fechas(select(Medicion).where(Medicion.estacion_id == e.id), Medicion.fecha_hora, d, h)
    meds = db.scalars(q.order_by(Medicion.fecha_hora.desc()).limit(LIMITE)).all()
    q = filtrar_fechas(select(Meteorologia).where(Meteorologia.estacion_id == e.id), Meteorologia.fecha_hora, d, h)
    clima = db.scalars(q.order_by(Meteorologia.fecha_hora.desc()).limit(LIMITE)).all()
    grupos: dict = {}
    for m in meds:
        grupos.setdefault(m.contaminante, []).append(m.valor_ugm3)
    resumenes = [[k, *(resumen(v)[x] for x in ("n", "promedio", "maximo", "minimo"))] for k, v in sorted(grupos.items())]
    secciones = [
        {"titulo": "Resumen por contaminante",
         "columnas": ["Contaminante", "Registros", "Promedio µg/m³", "Máximo µg/m³", "Mínimo µg/m³"], "filas": resumenes},
        {"titulo": "Mediciones", "columnas": ["Fecha y hora", "Contaminante", "Valor capturado", "Unidad", "µg/m³"],
         "filas": [[m.fecha_hora, m.contaminante, m.valor, m.unidad, m.valor_ugm3] for m in meds]},
        {"titulo": "Meteorología", "columnas": ["Fecha y hora", "Temperatura °C", "Viento m/s", "Dirección °", "Cardinal"],
         "filas": [[w.fecha_hora, w.temperatura, w.viento_velocidad, w.viento_direccion,
                    grados_a_cardinal(w.viento_direccion)] for w in clima]},
    ]
    info = (f"Latitud {e.latitud:.5f}, longitud {e.longitud:.5f}, elevación {e.elevacion:.0f} m.s.n.m. — "
            f"{'Activa' if e.activa else 'Desactivada'}. {e.ubicacion}")
    return _responder(formato, f"reporte_{e.codigo}", f"Reporte de estación {e.codigo}: {e.nombre}",
                      [info, _periodo(d, h)], secciones)


@router.get("/zonas-criticas")
def zonas_criticas(formato: Formato = "pdf", p: Parametros = Depends(), _=Depends(ver), db: Session = Depends(get_db)):
    m = p.mapa(db)
    columnas = ["Zona", "Latitud del máximo", "Longitud del máximo", "Área km²", "Máximo µg/m³",
                "Promedio µg/m³", "Nivel", "Estación cercana", "Distancia km"]
    tabla = lambda zonas: [[z["numero"], f"{z['punto_maximo'][0]:.5f}", f"{z['punto_maximo'][1]:.5f}", z["area_km2"],
                            z["maximo"], z["promedio"], z["nivel_nombre"], z["estacion_cercana"], z["distancia_km"]]
                           for z in zonas]
    secciones = [
        {"titulo": "Zonas sobre el umbral", "columnas": columnas, "filas": tabla(m["zonas_criticas"]["zonas"])},
        {"titulo": "Mayor concentración (10%)", "columnas": columnas,
         "filas": tabla(m["zonas_mayor_concentracion"]["zonas"])},
        {"titulo": "Estaciones", "columnas": ["Estación", "Nombre", "Valor medido µg/m³", "Máximo µg/m³", "Registros"],
         "filas": [[e["codigo"], e["nombre"], e["valor"], e["maximo"], e["n"]]
                   for e in sorted(m["estaciones"], key=lambda e: e["valor"], reverse=True)]},
    ]
    d, h = rango_fechas(p.desde, p.hasta)
    subtitulos = [
        _periodo(d, h) + (f" — Zona: {m['zona']}" if m["zona"] else ""),
        f"Método: {'Kriging ordinario' if p.metodo == 'kriging' else f'IDW, potencia {p.potencia:g}'}. "
        f"Umbral: nivel {m['zonas_criticas']['nivel_minimo']} (≥ {m['zonas_criticas']['umbral']:g} µg/m³).",
        m["aviso"],
    ]
    return _responder(formato, f"zonas_{p.contaminante.replace('.', '')}",
                      f"Zonas de mayor concentración: {m['nombre']}", subtitulos, secciones)
