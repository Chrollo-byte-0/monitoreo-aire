"""Configuración leída de variables de entorno (y del archivo .env si existe)."""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _cargar_env() -> None:
    ruta = BASE_DIR / ".env"
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8-sig").splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#") and "=" in linea:
            clave, valor = linea.split("=", 1)
            os.environ.setdefault(clave.strip(), valor.strip())


_cargar_env()

ENTORNO = os.getenv("ENTORNO", "desarrollo")
DATABASE_URL = os.getenv("DATABASE_URL") or f"sqlite:///{BASE_DIR / 'monitoreo.db'}"
SECRET_KEY = os.getenv("SECRET_KEY", "")
if not SECRET_KEY:
    if ENTORNO == "produccion":
        raise RuntimeError("Define SECRET_KEY en el archivo .env antes de usar ENTORNO=produccion")
    # En desarrollo se genera una clave temporal: las sesiones se cierran al reiniciar.
    SECRET_KEY = secrets.token_urlsafe(48)
elif len(SECRET_KEY) < 32:
    raise RuntimeError("SECRET_KEY debe tener al menos 32 caracteres")
SESION_MINUTOS = int(os.getenv("SESION_MINUTOS", "480"))
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
MAX_ARCHIVO_MB = 10
FRONTEND_DIR = BASE_DIR.parent / "frontend"
