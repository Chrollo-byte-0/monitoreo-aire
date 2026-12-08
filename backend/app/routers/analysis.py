"""Indicadores, estadísticas (RF-07.5/6), comparación temporal (RF-08) y correlación (RF-05.7)."""
from datetime import datetime, timedelta
from typing import Literal

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Contaminante, Estacion, Medicion, Meteorologia, Zona
from ..security import requiere
from ..services import surface
from .common import filtrar_fechas, rango_fechas

router = APIRouter(prefix="/api/analisis", tags=["Análisis"])
Agrupacion = Literal["dia", "semana", "mes", "anio"]


def clave_periodo(fecha: datetime, agrupacion: str) -> tuple[str, datetime, datetime]:
    """(etiqueta, inicio, fin) del día, semana (lunes a domingo), mes o año que contiene la fecha."""
    dia = datetime(fecha.year, fecha.month, fecha.day)
    if agrupacion == "dia":
        ini, fin, etiqueta = dia, dia + timedelta(days=1), f"{dia:%Y-%m-%d}"
    elif agrupacion == "semana":
        ini = dia - timedelta(days=dia.weekday())
        fin, etiqueta = ini + timedelta(days=7), f"Semana del {ini:%Y-%m-%d}"
    elif agrupacion == "mes":
        ini = dia.replace(day=1)
        fin, etiqueta = (ini + timedelta(days=32)).replace(day=1), f"{ini:%Y-%m}"
    else:
        ini, fin, etiqueta = datetime(dia.year, 1, 1), datetime(dia.year + 1, 1, 1), f"{dia.year}"
    return etiqueta, ini, fin - timedelta(seconds=1)


def resumen(valores) -> dict:
    v = np.asarray(valores, float)
    return {"n": int(v.size), "promedio": round(float(v.mean()), 3), "maximo": round(float(v.max()), 3),
            "minimo": round(float(v.min()), 3)}


def estadisticas_por_estacion(db, codigo, desde, hasta) -> list[dict]:
    """RF-07.5 y RF-07.6, ordenadas de mayor a menor registro."""
    q = (select(Estacion.codigo, Estacion.nombre, func.count(), func.avg(Medicion.valor_ugm3),
                func.max(Medicion.valor_ugm3), func.min(Medicion.valor_ugm3))
         .join(Medicion, Medicion.estacion_id == Estacion.id).where(Medicion.contaminante == codigo)
         .group_by(Estacion.codigo, Estacion.nombre))
    q = filtrar_fechas(q, Medicion.fecha_hora, desde, hasta)
    filas = [{"codigo": a, "nombre": b, "n": n, "promedio": round(float(p), 3), "maximo": round(float(mx), 3),
              "minimo": round(float(mn), 3)} for a, b, n, p, mx, mn in db.execute(q)]
    return sorted(filas, key=lambda f: f["maximo"], reverse=True)


def _contaminante(db, codigo) -> Contaminante:
    c = db.get(Contaminante, codigo)
    if not c:
        raise HTTPException(404, "Contaminante no encontrado")
    return c


@router.get("/panel")
def panel(_=Depends(requiere("ver_mapas")), db: Session = Depends(get_db)):
    """Indicadores generales: promedio de las últimas 24 horas con datos de cada contaminante."""
    indicadores = []
    for c in db.scalars(select(Contaminante).order_by(Contaminante.codigo)):
        ultima = db.scalar(select(func.max(Medicion.fecha_hora)).where(Medicion.contaminante == c.codigo))
        if not ultima:
            indicadores.append({"codigo": c.codigo, "nombre": c.nombre, "ultima": None})
            continue
        filas = estadisticas_por_estacion(db, c.codigo, ultima - timedelta(hours=24), ultima)
        promedio = sum(f["promedio"] * f["n"] for f in filas) / sum(f["n"] for f in filas)
        n = surface.nivel(promedio, c)
        indicadores.append({"codigo": c.codigo, "nombre": c.nombre, "ultima": ultima, "promedio": round(promedio, 2),
                            "maximo": max(f["maximo"] for f in filas), "estacion_maxima": filas[0]["codigo"],
                            "nivel": n, "nivel_nombre": surface.NIVELES[n], "color": surface.COLORES_NIVEL[n]})
    contar = lambda *q: db.scalar(q[0])
    return {"indicadores": indicadores,
            "totales": {"estaciones": contar(select(func.count()).select_from(Estacion)),
                        "estaciones_activas": contar(select(func.count()).select_from(Estacion)
                                                     .where(Estacion.activa.is_(True))),
                        "mediciones": contar(select(func.count()).select_from(Medicion)),
                        "zonas": contar(select(func.count()).select_from(Zona))}}


@router.get("/estadisticas")
def estadisticas(contaminante: str, desde: str | None = None, hasta: str | None = None,
                 _=Depends(requiere("ver_mapas")), db: Session = Depends(get_db)):
    c = _contaminante(db, contaminante)
    d, h = rango_fechas(desde, hasta)
    filas = estadisticas_por_estacion(db, c.codigo, d, h)
    total = None
    if filas:
        n = sum(f["n"] for f in filas)
        total = {"n": n, "promedio": round(sum(f["promedio"] * f["n"] for f in filas) / n, 3),
                 "maximo": max(f["maximo"] for f in filas), "minimo": min(f["minimo"] for f in filas)}
    return {"contaminante": c.codigo, "general": total, "estaciones": filas}


@router.get("/series")
def series(contaminante: str, agrupacion: Agrupacion = "dia", estacion_id: int | None = None,
           desde: str | None = None, hasta: str | None = None,
           _=Depends(requiere("ver_datos")), db: Session = Depends(get_db)):
    """RF-08.1: mediciones agrupadas por día, semana, mes o año."""
    c = _contaminante(db, contaminante)
    d, h = rango_fechas(desde, hasta)
    q = select(Medicion.fecha_hora, Medicion.valor_ugm3).where(Medicion.contaminante == c.codigo)
    if estacion_id:
        q = q.where(Medicion.estacion_id == estacion_id)
    grupos: dict = {}
    for fecha, valor in db.execute(filtrar_fechas(q, Medicion.fecha_hora, d, h)):
        etiqueta, ini, _fin = clave_periodo(fecha, agrupacion)
        grupos.setdefault((ini, etiqueta), []).append(valor)
    return {"contaminante": c.codigo, "agrupacion": agrupacion,
            "periodos": [{"periodo": k[1], "inicio": k[0], **resumen(v)} for k, v in sorted(grupos.items())]}


@router.get("/comparar")
def comparar(contaminante: str, fechas: list[str] = Query(...), agrupacion: Agrupacion = "dia",
             _=Depends(requiere("analizar")), db: Session = Depends(get_db)):
    """RF-08.2: compara por estación dos o más fechas (o las semanas, meses o años que las contienen)."""
    c = _contaminante(db, contaminante)
    periodos = []
    for texto in fechas:
        fecha = rango_fechas(texto, None)[0]
        if fecha is None:
            continue
        p = clave_periodo(fecha, agrupacion)
        if p not in periodos:
            periodos.append(p)
    if not 2 <= len(periodos) <= 5:
        raise HTTPException(400, "Elige entre 2 y 5 periodos distintos")
    columnas = []
    for etiqueta, ini, fin in periodos:
        columnas.append({f["codigo"]: f for f in estadisticas_por_estacion(db, c.codigo, ini, fin)})
    codigos = sorted(set().union(*columnas))
    filas = []
    for codigo in codigos:
        valores = [col[codigo]["promedio"] if codigo in col else None for col in columnas]
        base, ultimo = valores[0], valores[-1]
        cambio = None if base is None or ultimo is None else round(ultimo - base, 3)
        filas.append({"estacion": codigo, "promedios": valores, "cambio": cambio,
                      "cambio_porcentual": None if cambio is None or not base else round(cambio / base * 100, 1)})
    generales = []
    for (etiqueta, ini, fin), col in zip(periodos, columnas):
        n = sum(f["n"] for f in col.values())
        generales.append({"periodo": etiqueta, "n": n,
                          "promedio": round(sum(f["promedio"] * f["n"] for f in col.values()) / n, 3) if n else None,
                          "maximo": max((f["maximo"] for f in col.values()), default=None),
                          "minimo": min((f["minimo"] for f in col.values()), default=None)})
    return {"contaminante": c.codigo, "periodos": generales, "estaciones": filas}


@router.get("/correlacion")
def correlacion(contaminante: str, variable: Literal["temperatura", "viento_velocidad", "viento_direccion"],
                estacion_id: int | None = None, desde: str | None = None, hasta: str | None = None,
                _=Depends(requiere("analizar")), db: Session = Depends(get_db)):
    """RF-05.7: empareja mediciones y clima de la misma estación y hora."""
    c = _contaminante(db, contaminante)
    d, h = rango_fechas(desde, hasta)
    columna = getattr(Meteorologia, variable)
    qm = select(Meteorologia.estacion_id, Meteorologia.fecha_hora, columna).where(columna.is_not(None))
    qc = select(Medicion.estacion_id, Medicion.fecha_hora, Medicion.valor_ugm3).where(Medicion.contaminante == c.codigo)
    if estacion_id:
        qm = qm.where(Meteorologia.estacion_id == estacion_id)
        qc = qc.where(Medicion.estacion_id == estacion_id)
    hora = lambda f: f.replace(minute=0, second=0, microsecond=0)
    clima = {(e, hora(f)): v for e, f, v in db.execute(filtrar_fechas(qm, Meteorologia.fecha_hora, d, h))}
    pares = [(clima[(e, hora(f))], v) for e, f, v in db.execute(filtrar_fechas(qc, Medicion.fecha_hora, d, h))
             if (e, hora(f)) in clima]
    r = recta = None
    x = np.array([p[0] for p in pares]) if pares else np.array([])
    y = np.array([p[1] for p in pares]) if pares else np.array([])
    # La dirección es un ángulo (0° = 360°): una correlación lineal no tiene sentido.
    if variable != "viento_direccion" and len(pares) >= 3 and np.ptp(x) > 0 and np.ptp(y) > 0:
        r = float(np.corrcoef(x, y)[0, 1])
        m, b = np.polyfit(x, y, 1)
        recta = {"pendiente": float(m), "ordenada": float(b)}
    return {"contaminante": c.codigo, "variable": variable, "n": len(pares), "r": r, "recta": recta,
            "x": [round(float(v), 3) for v in x[:3000]], "y": [round(float(v), 3) for v in y[:3000]]}
