# Despliegue en AWS, paso a paso

```
Navegador ──HTTPS──> CloudFront ──┬── /*      ──> S3          (frontend: HTML, CSS, JS)
                                  └── /api/*  ──> EC2 :8000   (API en Python) ──5432──> RDS PostgreSQL
```

El frontend y la API salen por el mismo dominio de CloudFront: hay HTTPS sin comprar un dominio y no hace falta configurar CORS.

| Parte | Quién | Qué se despliega |
|---|---|---|
| A | Integrante 1 | Base de datos (RDS) |
| B | Integrante 2 | Backend (EC2) |
| C | Integrante 3 | Frontend (S3 + CloudFront) |

> La consola de AWS cambia de vez en cuando. Si un botón tiene otro nombre, busquen el equivalente.

## Antes de empezar

1. **Costos.** En la consola, abran *Billing and Cost Management* y revisen su plan y créditos.
   - Cuentas creadas desde el 15 de julio de 2025: funcionan con créditos; el plan gratuito dura 6 meses o hasta agotarlos.
   - Cuentas anteriores: el nivel gratuito era de 12 meses. Si ya pasaron, todo se cobra.
   - Las direcciones IPv4 públicas se cobran por hora (0.005 USD) fuera del nivel gratuito.
2. **Alerta de gasto.** *Billing → Budgets → Create budget*, con una cantidad pequeña y su correo.
3. **Región.** Usen la misma para todo (por ejemplo *US East (N. Virginia)*).
4. **Acceso del equipo.** No compartan la contraseña de la cuenta raíz. Graben las tres partes en la misma computadora o creen un usuario IAM para cada quien.
5. **Al grabar**, no muestren contraseñas, el archivo `.pem` ni la `SECRET_KEY`. Si algo se ve, cámbienlo después.

---

## Parte A · Base de datos (Integrante 1)

### A1. Crear dos grupos de seguridad

*EC2 → Security Groups → Create security group* (en la VPC por defecto):

| Nombre | Reglas de entrada | Para qué |
|---|---|---|
| `sg-aire-api` | ninguna por ahora | El servidor de la API |
| `sg-aire-bd` | tipo **PostgreSQL** (5432), origen: **`sg-aire-api`** | La base de datos |

Así la base de datos **solo** acepta conexiones del servidor de la API.

### A2. Crear la base de datos

*RDS → Databases → Create database*, con la configuración completa (no la creación rápida):

| Opción | Valor |
|---|---|
| Motor | PostgreSQL |
| Plantilla | *Free tier* o *Sandbox* (aparece una u otra según el plan) |
| Identificador | `aire-bd` |
| Usuario maestro | `aireadmin` |
| Credenciales | *Self managed*; contraseña larga **solo con letras y números** |
| Clase | `db.t4g.micro` o `db.t3.micro` |
| Almacenamiento | 20 GB, sin autoescalado |
| Conexión a EC2 | No conectar automáticamente |
| Acceso público | **No** |
| Grupo de seguridad | Elegir el existente `sg-aire-bd` (quitar `default`) |
| Configuración adicional → **Nombre de base de datos inicial** | **`monitoreo`** |

Esperen a que el estado sea *Available* y copien el **Endpoint** (termina en `.rds.amazonaws.com`).

**Qué explicar en el video:** qué es RDS, por qué no tiene acceso público, qué hace la regla del puerto 5432 y las tablas del sistema (`usuarios`, `zonas`, `puntos`, `modelos_elevacion`, `estaciones`, `contaminantes`, `mediciones`, `meteorologia`).

---

## Parte B · Backend (Integrante 2)

### B1. Crear el servidor

*EC2 → Instances → Launch instances*:

| Opción | Valor |
|---|---|
| Nombre | `aire-api` |
| Sistema | **Ubuntu Server 24.04 LTS** (64 bits, x86) |
| Tipo | `t3.micro` (o el que la consola marque como *Free tier eligible*) |
| Par de llaves | Crear `aire-llave` (formato `.pem`) y guardarlo bien |
| Red | Grupo de seguridad existente: `sg-aire-api`; asignar IP pública |
| Disco | 16 GB |

### B2. IP fija y acceso por SSH

1. *EC2 → Elastic IPs → Allocate*, luego *Associate* con `aire-api`. Así la dirección no cambia al reiniciar.
2. En `sg-aire-api` agreguen una regla de entrada: **SSH (22)**, origen **My IP**.
3. En la instancia copien el **Public IPv4 DNS** (`ec2-…amazonaws.com`).

### B3. Subir el proyecto

En su computadora, en PowerShell, dentro de la carpeta donde están `monitoreo-aire.zip` y `aire-llave.pem` (cambien `DNS`):

```powershell
icacls .\aire-llave.pem /inheritance:r /grant:r "$($env:USERNAME):(R)"
scp -i .\aire-llave.pem .\monitoreo-aire.zip ubuntu@DNS:~
ssh -i .\aire-llave.pem ubuntu@DNS
```

### B4. Instalar (ya dentro del servidor)

```bash
sudo apt update
sudo apt install -y python3-venv unzip postgresql-client fonts-dejavu-core
unzip monitoreo-aire.zip
cd ~/monitoreo-aire/backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### B5. Comprobar la conexión con la base de datos

Cambien `ENDPOINT`. Pide la contraseña de `aireadmin`; para salir escriban `\q`.

```bash
psql "host=ENDPOINT port=5432 dbname=monitoreo user=aireadmin sslmode=require"
```

Si dice que la base `monitoreo` no existe, conéctense con `dbname=postgres`, ejecuten `CREATE DATABASE monitoreo;` y repitan.

### B6. Configurar

```bash
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # copien el resultado
nano .env
chmod 600 .env
```

Valores que deben cambiar en `.env` (guardar con `Ctrl+O`, `Enter`; salir con `Ctrl+X`):

```
ENTORNO=produccion
DATABASE_URL=postgresql+psycopg://aireadmin:CONTRASEÑA_BD@ENDPOINT:5432/monitoreo?sslmode=require
SECRET_KEY=(el texto largo que generaron)
ADMIN_PASSWORD=(una contraseña nueva, 8+ con letras y números)
DEMO_PASSWORD=(otra contraseña nueva)
```

En producción el sistema **rechaza** las contraseñas de ejemplo.

### B7. Crear las tablas y dejar la API encendida

```bash
.venv/bin/python seed.py --demo
sudo cp ~/monitoreo-aire/deploy/monitoreo.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now monitoreo
systemctl status monitoreo --no-pager
curl http://localhost:8000/api/salud
```

El último comando debe responder `{"estado":"ok","base_de_datos":"postgresql"}`.

**Qué explicar en el video:** qué es EC2, para qué sirve la IP elástica, qué contiene `.env` (sin mostrar los valores), qué hace `systemd` (reinicia la API si se cae o si se reinicia el servidor).

---

## Parte C · Frontend y CloudFront (Integrante 3)

### C1. Subir el frontend a S3

1. *S3 → Create bucket*, nombre único (por ejemplo `aire-front-SUMATRICULA`), con **Block all public access activado**.
2. *Upload* y arrastren **el contenido** de la carpeta `frontend` (no la carpeta). En la raíz del bucket deben quedar `index.html`, `config.js` y las carpetas `css`, `js` y `vendor`.

`config.js` se queda como está (`API_BASE: ""`).

### C2. Crear la distribución

*CloudFront → Create distribution*:

1. Si pide elegir plan: elijan *Pay as you go* (pago por uso). Tiene una cuota gratuita mensual amplia, y las cuentas en *Free plan* de AWS no pueden usar los planes de tarifa fija.
2. Origen: **Amazon S3**, su bucket. Dejen marcada la opción que permite a CloudFront acceder al bucket privado (crea el *Origin access control* y la política del bucket).
3. Configuración de caché: la recomendada.
4. Protecciones de seguridad (WAF): con pago por uso tienen costo extra; para el proyecto pueden dejarlas desactivadas.
5. Al terminar: pestaña *General → Settings → Edit → Default root object*: `index.html`.

### C3. Conectar la API

Pestaña **Origins → Create origin**:

| Opción | Valor |
|---|---|
| Origin domain | El **Public IPv4 DNS** de EC2 (no la IP) |
| Protocol | **HTTP only** |
| HTTP port | **8000** |
| Nombre | `api-ec2` |

Pestaña **Behaviors → Create behavior**:

| Opción | Valor |
|---|---|
| Path pattern | `/api/*` |
| Origin | `api-ec2` |
| Viewer protocol policy | Redirect HTTP to HTTPS |
| Allowed HTTP methods | **GET, HEAD, OPTIONS, PUT, POST, PATCH, DELETE** |
| Cache policy | **CachingDisabled** |
| Origin request policy | **AllViewerExceptHostHeader** |

La última política es necesaria para que lleguen a la API los filtros de la URL y el encabezado `Authorization` (la sesión).

### C4. Permitir que CloudFront llegue al servidor

En `sg-aire-api` agreguen una regla de entrada: **Custom TCP, puerto 8000**, origen la lista administrada **`com.amazonaws.global.cloudfront.origin-facing`**.
Así nadie puede llamar al puerto 8000 directamente, solo CloudFront. Esa lista ocupa gran parte del límite de reglas; si AWS marca error de límite, pongan la regla en un grupo de seguridad nuevo y asígnenlo también a la instancia.

### C5. Probar

Esperen a que la distribución termine de desplegarse y abran (cambien el dominio):

1. `https://dXXXX.cloudfront.net/api/salud` → responde `"postgresql"`.
2. `https://dXXXX.cloudfront.net` → pantalla de inicio de sesión.
3. Entren como `admin`, generen un mapa, descarguen un reporte y registren una medición.

**Qué explicar en el video:** por qué el bucket es privado, qué hace cada comportamiento de CloudFront, por qué la API no se guarda en caché.

> Nota técnica para la exposición: el usuario siempre navega por HTTPS. El tramo CloudFront → EC2 va por HTTP, restringido a las direcciones de CloudFront. En un sistema real se pondría también HTTPS en ese tramo.

---

## Actualizar después de un cambio

- **Frontend:** vuelvan a subir los archivos a S3 y creen una invalidación en CloudFront con la ruta `/*`.
- **Backend:** suban el zip nuevo con `scp` y ejecuten:

```bash
cd ~ && unzip -o monitoreo-aire.zip
cd monitoreo-aire/backend && .venv/bin/pip install -r requirements.txt
sudo systemctl restart monitoreo
```

## Si algo falla

| Síntoma | Revisar |
|---|---|
| `psql` se queda esperando | Regla 5432 de `sg-aire-bd` y que EC2 tenga `sg-aire-api` |
| El servicio no arranca | `journalctl -u monitoreo -n 50 --no-pager` (casi siempre es un dato de `.env`) |
| Error de conexión con símbolos en la contraseña | Usen solo letras y números en la contraseña de la base de datos |
| 502 o 504 en `/api/…` | Servicio encendido, regla del puerto 8000, origen en *HTTP only* y puerto 8000 |
| *Access Denied* al abrir la página | *Default root object* y que los archivos estén en la raíz del bucket |
| Inicia sesión y enseguida dice que expiró | Falta la política *AllViewerExceptHostHeader* en `/api/*` |
| Error al guardar (403) pero sí deja consultar | Faltan métodos permitidos en `/api/*` |
| Página en blanco | Estructura de carpetas en S3; abran la consola del navegador (F12) |

## Cuando ya esté calificado

Para que no siga cobrando: deshabiliten y eliminen la distribución de CloudFront (si tiene plan, cancélenlo antes), vacíen y borren el bucket, terminen la instancia EC2, **liberen la IP elástica** y eliminen la base de datos RDS (y sus *snapshots*).
