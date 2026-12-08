"""Tablas de la base de datos."""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class Usuario(Base):
    __tablename__ = "usuarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    nombre: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(100))
    rol: Mapped[str] = mapped_column(String(20))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    # Al cerrar sesión o cambiar la clave se incrementa y los tokens anteriores dejan de servir.
    version_token: Mapped[int] = mapped_column(Integer, default=0)
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Zona(Base):
    __tablename__ = "zonas"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), unique=True)
    descripcion: Mapped[str] = mapped_column(String(500), default="")
    poligono: Mapped[list] = mapped_column(JSON)  # [[lat, lon], ...]
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class PuntoGeografico(Base):
    __tablename__ = "puntos"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), default="")
    latitud: Mapped[float] = mapped_column(Float)
    longitud: Mapped[float] = mapped_column(Float)
    elevacion: Mapped[float | None] = mapped_column(Float, nullable=True)  # m.s.n.m.
    zona_id: Mapped[int | None] = mapped_column(ForeignKey("zonas.id", ondelete="SET NULL"), nullable=True)
    origen: Mapped[str] = mapped_column(String(30), default="manual")
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class ModeloElevacion(Base):
    """Modelo digital de elevación (DEM) en una malla regular. La fila 0 es el sur."""
    __tablename__ = "modelos_elevacion"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    formato: Mapped[str] = mapped_column(String(20))
    filas: Mapped[int] = mapped_column(Integer)
    columnas: Mapped[int] = mapped_column(Integer)
    lat_min: Mapped[float] = mapped_column(Float)
    lat_max: Mapped[float] = mapped_column(Float)
    lon_min: Mapped[float] = mapped_column(Float)
    lon_max: Mapped[float] = mapped_column(Float)
    datos: Mapped[bytes] = mapped_column(LargeBinary)  # float32 comprimido con zlib
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Estacion(Base):
    __tablename__ = "estaciones"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    nombre: Mapped[str] = mapped_column(String(120))
    descripcion: Mapped[str] = mapped_column(String(500), default="")
    ubicacion: Mapped[str] = mapped_column(String(250), default="")
    latitud: Mapped[float] = mapped_column(Float)
    longitud: Mapped[float] = mapped_column(Float)
    elevacion: Mapped[float] = mapped_column(Float)
    activa: Mapped[bool] = mapped_column(Boolean, default=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)


class Contaminante(Base):
    """Catálogo configurable: rangos válidos y umbrales, siempre en µg/m³."""
    __tablename__ = "contaminantes"
    codigo: Mapped[str] = mapped_column(String(10), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80))
    masa_molar: Mapped[float | None] = mapped_column(Float, nullable=True)  # g/mol (solo gases)
    minimo: Mapped[float] = mapped_column(Float)
    maximo: Mapped[float] = mapped_column(Float)
    umbral_moderado: Mapped[float] = mapped_column(Float)
    umbral_malo: Mapped[float] = mapped_column(Float)
    umbral_muy_malo: Mapped[float] = mapped_column(Float)


class Medicion(Base):
    __tablename__ = "mediciones"
    __table_args__ = (UniqueConstraint("estacion_id", "contaminante", "fecha_hora", name="uq_medicion"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    estacion_id: Mapped[int] = mapped_column(ForeignKey("estaciones.id", ondelete="CASCADE"), index=True)
    contaminante: Mapped[str] = mapped_column(ForeignKey("contaminantes.codigo"), index=True)
    fecha_hora: Mapped[datetime] = mapped_column(DateTime, index=True)
    valor: Mapped[float] = mapped_column(Float)  # como se capturó
    unidad: Mapped[str] = mapped_column(String(10))
    valor_ugm3: Mapped[float] = mapped_column(Float)  # normalizado para mapas y estadísticas
    registrado_por: Mapped[str] = mapped_column(String(40), default="")
    modificado_en: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    estacion: Mapped[Estacion] = relationship()


class Meteorologia(Base):
    __tablename__ = "meteorologia"
    __table_args__ = (UniqueConstraint("estacion_id", "fecha_hora", name="uq_meteo"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    estacion_id: Mapped[int] = mapped_column(ForeignKey("estaciones.id", ondelete="CASCADE"), index=True)
    fecha_hora: Mapped[datetime] = mapped_column(DateTime, index=True)
    temperatura: Mapped[float | None] = mapped_column(Float, nullable=True)  # °C
    viento_velocidad: Mapped[float | None] = mapped_column(Float, nullable=True)  # m/s
    viento_direccion: Mapped[float | None] = mapped_column(Float, nullable=True)  # grados desde el norte
    registrado_por: Mapped[str] = mapped_column(String(40), default="")
    modificado_en: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    estacion: Mapped[Estacion] = relationship()


CONTAMINANTES_INICIALES = [
    # Rangos y umbrales de EJEMPLO. Ajustarlos en Administración según la norma vigente.
    dict(codigo="PM2.5", nombre="Partículas PM2.5", masa_molar=None, minimo=0, maximo=1000,
         umbral_moderado=25, umbral_malo=45, umbral_muy_malo=79),
    dict(codigo="PM10", nombre="Partículas PM10", masa_molar=None, minimo=0, maximo=2000,
         umbral_moderado=50, umbral_malo=75, umbral_muy_malo=155),
    dict(codigo="NO2", nombre="Dióxido de nitrógeno (NO₂)", masa_molar=46.0055, minimo=0, maximo=2000,
         umbral_moderado=100, umbral_malo=200, umbral_muy_malo=400),
    dict(codigo="SO2", nombre="Dióxido de azufre (SO₂)", masa_molar=64.066, minimo=0, maximo=3000,
         umbral_moderado=100, umbral_malo=350, umbral_muy_malo=500),
    dict(codigo="CO", nombre="Monóxido de carbono (CO)", masa_molar=28.010, minimo=0, maximo=100000,
         umbral_moderado=8000, umbral_malo=12000, umbral_muy_malo=17000),
    dict(codigo="O3", nombre="Ozono (O₃)", masa_molar=47.998, minimo=0, maximo=1500,
         umbral_moderado=100, umbral_malo=160, umbral_muy_malo=240),
]
