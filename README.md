# AireMonitor · Sistema de monitoreo de contaminación del aire

Plataforma web para registrar, mapear y comparar la concentración de contaminantes atmosféricos.
Proyecto de **Cálculo de Varias Variables** (2026.C4).

## Qué incluye

| Carpeta | Contenido |
|---|---|
| `backend/` | API en Python (FastAPI + SQLAlchemy) y pruebas automáticas |
| `frontend/` | Interfaz web (HTML, CSS y JavaScript; mapas con Leaflet y 3D con Plotly) |
| `datos_ejemplo/` | Archivos para probar las importaciones |
| `deploy/` | Servicio para dejar la API encendida en el servidor |
| `docs/` | [Despliegue en AWS](docs/DESPLIEGUE_AWS.md), [guiones de video](docs/GUION_VIDEOS.md), [cálculo usado](docs/CALCULO.md), [requisitos cumplidos](docs/REQUISITOS.md) |

## Probarlo en tu computadora (Windows)

Necesitas **Python 3.10 o más nuevo** (al instalarlo marca *Add python.exe to PATH*).

**Opción rápida:** doble clic en `iniciar.bat`. La primera vez instala todo, carga los datos de demostración y abre el sistema.

**Opción manual** (PowerShell, dentro de la carpeta del proyecto):

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
.\.venv\Scripts\python seed.py --demo
.\.venv\Scripts\python -m uvicorn app.main:app
```

Abre <http://localhost:8000>. Para detenerlo, `Ctrl + C`.

En tu computadora se usa **SQLite** (no hay que instalar ninguna base de datos). En AWS se usa **PostgreSQL**; solo cambia `DATABASE_URL`.

## Usuarios de demostración

Las claves son las que están en `backend/.env` (`ADMIN_PASSWORD` y `DEMO_PASSWORD`).

| Usuario | Rol | Puede |
|---|---|---|
| `admin` | Administrador | Todo: usuarios, estaciones, umbrales, datos y análisis |
| `tecnico` | Técnico ambiental | Registrar mediciones, clima y geografía |
| `analista` | Analista ambiental | Consultar datos, generar y exportar mapas, comparar fechas |
| `consulta` | Usuario de consulta | Ver panel, mapas, terreno 3D, estaciones y reportes |

## Importar los archivos de ejemplo

Con los datos de demostración cargados:

| Pantalla | Archivo |
|---|---|
| Mediciones → Importar desde archivo | `mediciones.csv` (trae **2 filas con error a propósito**, para mostrar la validación) |
| Meteorología → Importar desde archivo | `meteorologia.csv` |
| Geografía → Puntos y elevaciones | `puntos.csv`, `puntos.xlsx`, `puntos.kml` o `zona_y_punto.geojson` |
| Geografía → Modelos de elevación | `relieve_sintetico.asc` |

## Pruebas automáticas

```powershell
cd backend
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest -q tests
```

## Cosas que deben saber antes de exponer

- Los datos de demostración y el relieve son **inventados**. No representan la calidad del aire real de Chiapas.
- Los rangos y umbrales de los contaminantes son **valores de ejemplo**. Se cambian en *Administración* y conviene ajustarlos a la norma ambiental vigente.
- Los círculos del mapa son **mediciones**; la superficie de color es una **estimación** (IDW o Kriging).
- Los GeoTIFF deben tener una sola banda y estar en coordenadas geográficas (WGS84, EPSG:4326). Cada archivo puede pesar hasta 10 MB.
- El mapa base (OpenStreetMap) necesita internet.

## Usar un relieve real (opcional)

En [OpenTopography](https://opentopography.org/) se puede descargar un modelo de elevación de la zona.
Elijan una resolución de 90 m (SRTM GL3), un recuadro pequeño y el formato **Arc ASCII Grid** (`.asc`), y súbanlo en *Geografía → Modelos de elevación*.
