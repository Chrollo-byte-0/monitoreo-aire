"""RF-10.2 y RF-10.3: usuarios y roles. Configuración de rangos y umbrales."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Contaminante, Usuario
from ..security import PERMISOS, ROLES, cifrar, requiere, validar_password

router = APIRouter(prefix="/api", tags=["Administración"])
solo_admin = requiere("administrar")


class UsuarioNuevo(BaseModel):
    usuario: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9._-]+$")
    nombre: str = Field(min_length=2, max_length=120)
    rol: str
    password: str


class UsuarioCambios(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    rol: str
    activo: bool = True
    password: str | None = None  # solo si el administrador la restablece


class ConfigContaminante(BaseModel):
    minimo: float = Field(ge=0, allow_inf_nan=False)
    maximo: float = Field(gt=0, allow_inf_nan=False)
    umbral_moderado: float = Field(gt=0, allow_inf_nan=False)
    umbral_malo: float = Field(gt=0, allow_inf_nan=False)
    umbral_muy_malo: float = Field(gt=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def orden(self):
        if self.minimo >= self.maximo:
            raise ValueError("El mínimo debe ser menor que el máximo")
        if not self.umbral_moderado < self.umbral_malo < self.umbral_muy_malo:
            raise ValueError("Los umbrales deben ir en orden: moderado < malo < muy malo")
        return self


def _salida(u: Usuario) -> dict:
    return {"id": u.id, "usuario": u.usuario, "nombre": u.nombre, "rol": u.rol,
            "rol_nombre": ROLES.get(u.rol, u.rol), "activo": u.activo, "creado_en": u.creado_en}


def _revisar(rol: str, password: str | None):
    if rol not in ROLES:
        raise HTTPException(400, "Rol desconocido")
    if password is not None:
        try:
            validar_password(password)
        except ValueError as e:
            raise HTTPException(400, str(e))


@router.get("/roles")
def roles(_=Depends(solo_admin)):
    return [{"rol": r, "nombre": n, "permisos": sorted(PERMISOS[r])} for r, n in ROLES.items()]


@router.get("/usuarios")
def listar(_=Depends(solo_admin), db: Session = Depends(get_db)):
    return [_salida(u) for u in db.scalars(select(Usuario).order_by(Usuario.usuario))]


@router.post("/usuarios", status_code=201)
def crear(datos: UsuarioNuevo, _=Depends(solo_admin), db: Session = Depends(get_db)):
    _revisar(datos.rol, datos.password)
    nombre = datos.usuario.lower()
    if db.scalar(select(Usuario).where(func.lower(Usuario.usuario) == nombre)):
        raise HTTPException(409, "Ese nombre de usuario ya existe")
    u = Usuario(usuario=nombre, nombre=datos.nombre.strip(), rol=datos.rol, password_hash=cifrar(datos.password))
    db.add(u)
    db.commit()
    return _salida(u)


@router.put("/usuarios/{usuario_id}")
def editar(usuario_id: int, datos: UsuarioCambios, yo: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    u = db.get(Usuario, usuario_id)
    if not u:
        raise HTTPException(404, "Usuario no encontrado")
    _revisar(datos.rol, datos.password or None)
    if u.id == yo.id and (datos.rol != "administrador" or not datos.activo):
        raise HTTPException(400, "No puedes quitarte a ti mismo el rol de administrador ni desactivarte")
    cambia_acceso = (datos.rol != u.rol or datos.activo != u.activo or bool(datos.password))
    u.nombre, u.rol, u.activo = datos.nombre.strip(), datos.rol, datos.activo
    if datos.password:
        u.password_hash = cifrar(datos.password)
    if cambia_acceso and u.id != yo.id:
        u.version_token += 1
    db.commit()
    return _salida(u)


@router.delete("/usuarios/{usuario_id}")
def eliminar(usuario_id: int, yo: Usuario = Depends(solo_admin), db: Session = Depends(get_db)):
    u = db.get(Usuario, usuario_id)
    if not u:
        raise HTTPException(404, "Usuario no encontrado")
    if u.id == yo.id:
        raise HTTPException(400, "No puedes eliminar tu propia cuenta")
    db.delete(u)
    db.commit()
    return {"mensaje": "Usuario eliminado"}


def contaminante_dict(c: Contaminante) -> dict:
    return {k: getattr(c, k) for k in ("codigo", "nombre", "masa_molar", "minimo", "maximo",
                                       "umbral_moderado", "umbral_malo", "umbral_muy_malo")}


@router.get("/contaminantes")
def contaminantes(_=Depends(requiere("ver_mapas")), db: Session = Depends(get_db)):
    return [contaminante_dict(c) for c in db.scalars(select(Contaminante).order_by(Contaminante.codigo))]


@router.put("/contaminantes/{codigo}")
def configurar(codigo: str, datos: ConfigContaminante, _=Depends(solo_admin), db: Session = Depends(get_db)):
    c = db.get(Contaminante, codigo)
    if not c:
        raise HTTPException(404, "Contaminante no encontrado")
    for clave, valor in datos.model_dump().items():
        setattr(c, clave, valor)
    db.commit()
    return contaminante_dict(c)
