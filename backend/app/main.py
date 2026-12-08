"""Punto de entrada de la API.  Ejecutar desde la carpeta backend:  uvicorn app.main:app --reload"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from .config import CORS_ORIGINS, ENTORNO, FRONTEND_DIR
from .database import Base, SessionLocal, engine
from .models import Contaminante, CONTAMINANTES_INICIALES
from .routers import admin, analysis, auth, geo, maps, measurements, meteo, reports, stations


def preparar_base() -> None:
    """Crea las tablas que falten y carga el catálogo de contaminantes."""
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        for datos in CONTAMINANTES_INICIALES:
            if not db.get(Contaminante, datos["codigo"]):
                db.add(Contaminante(**datos))
        db.commit()


@asynccontextmanager
async def ciclo(_app: FastAPI):
    preparar_base()
    yield


produccion = ENTORNO == "produccion"
app = FastAPI(title="Monitoreo de contaminación del aire", version="1.0", lifespan=ciclo,
              docs_url=None if produccion else "/api/docs", redoc_url=None,
              openapi_url=None if produccion else "/api/openapi.json")
app.add_middleware(GZipMiddleware, minimum_size=2000)
if CORS_ORIGINS:
    app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"],
                       allow_headers=["Authorization", "Content-Type"], expose_headers=["Content-Disposition"])


@app.exception_handler(RequestValidationError)
async def datos_invalidos(_: Request, error: RequestValidationError):
    mensajes = []
    for e in error.errors():
        campo = ".".join(str(x) for x in e["loc"][1:]) or "datos"
        mensajes.append(f"{campo}: {e['msg'].removeprefix('Value error, ')}")
    return JSONResponse({"detail": "Revisa los datos. " + "; ".join(mensajes)}, status_code=422)


@app.get("/api/salud", tags=["Sistema"])
def salud():
    with engine.connect() as conexion:
        conexion.execute(text("SELECT 1"))
    return {"estado": "ok", "base_de_datos": engine.dialect.name}


for modulo in (auth, admin, geo, stations, measurements, meteo, maps, analysis, reports):
    app.include_router(modulo.router)

# En tu computadora el mismo servidor entrega el frontend; en AWS lo hace S3 + CloudFront.
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
