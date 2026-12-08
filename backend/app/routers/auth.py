"""RF-10.1 y RF-10.2: inicio y cierre de sesión, cambio de contraseña."""
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Usuario
from ..security import PERMISOS, ROLES, cifrar, crear_token, usuario_actual, validar_password, verificar

router = APIRouter(prefix="/api/auth", tags=["Sesión"])

# Bloqueo temporal tras varios intentos fallidos (en memoria del servidor).
_fallos: dict[str, list[float]] = {}
MAX_FALLOS, VENTANA = 5, 60


class Credenciales(BaseModel):
    usuario: str
    password: str


class CambioPassword(BaseModel):
    actual: str
    nueva: str


def perfil(u: Usuario) -> dict:
    return {"id": u.id, "usuario": u.usuario, "nombre": u.nombre, "rol": u.rol,
            "rol_nombre": ROLES.get(u.rol, u.rol), "permisos": sorted(PERMISOS.get(u.rol, set()))}


@router.post("/login")
def iniciar_sesion(datos: Credenciales, db: Session = Depends(get_db)):
    nombre = datos.usuario.strip().lower()
    ahora = time.time()
    recientes = [t for t in _fallos.get(nombre, []) if ahora - t < VENTANA]
    if len(recientes) >= MAX_FALLOS:
        raise HTTPException(429, "Demasiados intentos. Espera un minuto.")
    u = db.scalar(select(Usuario).where(func.lower(Usuario.usuario) == nombre))
    if u is None or not u.activo or not verificar(datos.password, u.password_hash):
        _fallos[nombre] = recientes + [ahora]
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    _fallos.pop(nombre, None)
    return {"token": crear_token(u), "usuario": perfil(u)}


@router.post("/logout")
def cerrar_sesion(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    u.version_token += 1
    db.commit()
    return {"mensaje": "Sesión cerrada"}


@router.get("/yo")
def yo(u: Usuario = Depends(usuario_actual)):
    return perfil(u)


@router.post("/password")
def cambiar_password(datos: CambioPassword, u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    if not verificar(datos.actual, u.password_hash):
        raise HTTPException(400, "La contraseña actual no es correcta")
    try:
        validar_password(datos.nueva)
    except ValueError as e:
        raise HTTPException(400, str(e))
    u.password_hash = cifrar(datos.nueva)
    u.version_token += 1
    db.commit()
    return {"token": crear_token(u), "mensaje": "Contraseña actualizada"}
