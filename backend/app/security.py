"""Contraseñas, tokens de sesión y permisos por rol."""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import SECRET_KEY, SESION_MINUTOS
from .database import get_db
from .models import Usuario

ROLES = {
    "administrador": "Administrador",
    "tecnico": "Técnico ambiental",
    "analista": "Analista ambiental",
    "consulta": "Usuario de consulta",
}

_TODOS = {"ver_mapas", "ver_reportes"}
PERMISOS = {
    "administrador": _TODOS | {"ver_datos", "registrar_datos", "gestionar_geografia",
                               "analizar", "gestionar_estaciones", "administrar"},
    "tecnico": _TODOS | {"ver_datos", "registrar_datos", "gestionar_geografia"},
    "analista": _TODOS | {"ver_datos", "analizar"},
    "consulta": set(_TODOS),
}


def validar_password(clave: str) -> str:
    if len(clave) < 8 or not any(c.isalpha() for c in clave) or not any(c.isdigit() for c in clave):
        raise ValueError("La contraseña necesita al menos 8 caracteres, con letras y números")
    if len(clave.encode("utf-8")) > 72:
        raise ValueError("La contraseña es demasiado larga (máximo 72 bytes)")
    return clave


def cifrar(clave: str) -> str:
    return bcrypt.hashpw(clave.encode("utf-8"), bcrypt.gensalt()).decode()


def verificar(clave: str, hash_guardado: str) -> bool:
    try:
        return bcrypt.checkpw(clave.encode("utf-8"), hash_guardado.encode())
    except ValueError:
        return False


def crear_token(usuario: Usuario) -> str:
    expira = datetime.now(timezone.utc) + timedelta(minutes=SESION_MINUTOS)
    carga = {"sub": str(usuario.id), "ver": usuario.version_token, "exp": expira}
    return jwt.encode(carga, SECRET_KEY, algorithm="HS256")


_portador = HTTPBearer(auto_error=False)


def usuario_actual(
    credenciales: HTTPAuthorizationCredentials | None = Depends(_portador),
    db: Session = Depends(get_db),
) -> Usuario:
    error = HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesión no válida o expirada")
    if credenciales is None:
        raise error
    try:
        carga = jwt.decode(credenciales.credentials, SECRET_KEY, algorithms=["HS256"])
        usuario = db.get(Usuario, int(carga["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise error
    if usuario is None or not usuario.activo or usuario.version_token != carga.get("ver"):
        raise error
    return usuario


def requiere(permiso: str):
    """Dependencia de FastAPI: solo deja pasar a los roles que tienen el permiso."""
    def comprobar(usuario: Usuario = Depends(usuario_actual)) -> Usuario:
        if permiso not in PERMISOS.get(usuario.rol, set()):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Tu rol no tiene permiso para esta acción")
        return usuario
    return comprobar
