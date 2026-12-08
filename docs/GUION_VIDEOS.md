# Guiones de los videos

Lo que pide el anuncio del 25 de noviembre:

| Video | Duración | Contenido |
|---|---|---|
| 1. Marketing | 3 a 5 min | Promoción del sistema |
| 2. Diseño, código e implementación | 15 a 20 min | Cómo está hecho y cómo funciona |
| 3. Despliegue | Sin límite (pueden ser varios) | Pasos detallados, con la cara en pequeño mientras hablan; **los 3 muestran alguna parte** |

Al final se comparte la carpeta de Drive donde están los videos.

## Antes de grabar

- [ ] Sistema funcionando (local o en AWS) con los datos de demostración.
- [ ] Cada integrante ensayó su parte y puede explicarla **con sus palabras**.
- [ ] Grabador listo. Con [OBS Studio](https://obsproject.com/): una fuente *Captura de pantalla* y encima una *Cámara* pequeña en una esquina.
- [ ] Zoom del navegador y de la terminal al 125 % o más.
- [ ] Notificaciones apagadas. Ninguna contraseña, llave `.pem` ni `SECRET_KEY` a la vista.
- [ ] Prueba de 30 segundos para revisar audio.

---

## Video 1 · Marketing (meta: 4 minutos)

| Tiempo | En pantalla | Texto sugerido |
|---|---|---|
| 0:00 – 0:30 | Imágenes propias de la ciudad: tráfico, avenidas, cielo | «El aire que respiramos no se ve igual en todas partes. ¿Sabes dónde se concentra más la contaminación?» |
| 0:30 – 1:00 | Logo/título *AireMonitor* y el equipo | «Somos [nombres]. Creamos AireMonitor, una plataforma web para entender la contaminación de una región.» |
| 1:00 – 1:40 | Panel con indicadores | «De un vistazo: el estado de cada contaminante y qué estaciones registran más.» |
| 1:40 – 2:30 | Mapa: cambiar contaminante y fecha; zonas críticas | «Con las mediciones de las estaciones, estima mapas completos y señala las zonas que necesitan atención.» |
| 2:30 – 3:00 | Terreno 3D girando, con la contaminación encima | «Y las muestra sobre el relieve en tres dimensiones.» |
| 3:00 – 3:30 | Comparación de fechas; descarga de un reporte | «Compara días, semanas o meses y genera reportes en PDF o Excel.» |
| 3:30 – 4:00 | Cuatro usuarios; cierre con título | «Para administradores, técnicos, analistas y público. AireMonitor: ver el aire para decidir mejor.» |

Aclaren en pantalla: **«Datos de demostración»**. No presenten los valores como mediciones reales.
Usen música e imágenes propias o con licencia libre.

---

## Video 2 · Diseño, código e implementación (meta: 17 minutos)

### Integrante 1 · Problema y diseño (5 min)

| Min | Mostrar | Explicar |
|---|---|---|
| 0:00 – 1:00 | Documento del proyecto | Problema, objetivo y los 4 usuarios |
| 1:00 – 2:00 | `docs/REQUISITOS.md` | Los 10 grupos de requerimientos |
| 2:00 – 3:15 | Diagrama de `DESPLIEGUE_AWS.md` | Frontend, API y base de datos: qué hace cada uno |
| 3:15 – 4:15 | `backend/app/models.py` | Las 8 tablas y cómo se relacionan (una estación tiene muchas mediciones) |
| 4:15 – 5:00 | `backend/app/security.py` | Roles, permisos, contraseñas cifradas (bcrypt) y token de sesión |

### Integrante 2 · Código y cálculo (6.5 min)

| Min | Mostrar | Explicar |
|---|---|---|
| 5:00 – 5:45 | Árbol de `backend/app` | `routers` recibe peticiones; `services` hace los cálculos |
| 5:45 – 6:30 | `routers/measurements.py` (`validar`) y `services/units.py` | Validación de rango y conversión ppm → µg/m³ |
| 6:30 – 7:45 | Ejemplo a mano de `CALCULO.md` y función `idw` | Cómo se estima un punto sin estación |
| 7:45 – 8:45 | Funciones `ajustar_variograma` y `kriging` | Variograma, sistema lineal y restricción Σw = 1 |
| 8:45 – 10:15 | `services/surface.py` (`generar`) | Gradiente, integral doble, máximos y zonas críticas |
| 10:15 – 11:00 | `routers/maps.py` (`terreno`) y `frontend/js/pages/terreno.js` | Superficie z = h(x, y), pendiente y color C(x, y) |
| 11:00 – 11:30 | Terminal: `python -m pytest -q tests` | Las pruebas automáticas |

### Integrante 3 · Sistema funcionando (5.5 min)

| Min | Hacer | RF |
|---|---|---|
| 11:30 – 12:00 | Entrar como `admin`; recorrer el Panel | 10.1, 07.5, 07.6 |
| 12:00 – 12:50 | Geografía: punto nuevo, importar `puntos.kml`, dibujar un polígono | 01 |
| 12:50 – 13:20 | Estaciones: mapa, historial, desactivar y activar | 03 |
| 13:20 – 14:10 | Mediciones: registrar, provocar un error de rango, importar `mediciones.csv`, corregir | 04 |
| 14:10 – 14:35 | Meteorología: registrar y relacionar con PM2.5 | 05 |
| 14:35 – 15:30 | Mapa: IDW contra Kriging, gradiente, zonas críticas, exportar PDF | 06, 07 |
| 15:30 – 15:55 | Terreno 3D con contaminante | 02, 06.8 |
| 15:55 – 16:30 | Comparar fechas y descargar un reporte | 08, 09 |
| 16:30 – 17:00 | Entrar como `consulta` (menú reducido) y cerrar con conclusiones | 10.3 |

---

## Video(s) 3 · Despliegue

Sigan `DESPLIEGUE_AWS.md`. Cada integrante graba su parte, **con su cara en pequeño** y mostrando cada paso, sin cortes que oculten la configuración (sí pueden cortar los tiempos de espera).

| Video | Quién | Abrir diciendo | Cerrar mostrando |
|---|---|---|---|
| 3A Base de datos | Integrante 1 | Nombre, parte y arquitectura | RDS en *Available* y la regla 5432 |
| 3B Backend | Integrante 2 | Nombre y de dónde continúa | `curl /api/salud` responde `postgresql` |
| 3C Frontend | Integrante 3 | Nombre y de dónde continúa | El sistema abierto desde la URL de CloudFront |

Cierre conjunto: en el 3C, consultar con `psql` desde EC2 una medición recién registrada en la página. Demuestra que las tres partes están conectadas:

```sql
SELECT * FROM mediciones ORDER BY id DESC LIMIT 3;
```

---

## Preguntas que les pueden hacer

| Pregunta | Idea central de la respuesta |
|---|---|
| ¿Los valores entre estaciones son reales? | No: son estimaciones por interpolación |
| ¿IDW o Kriging? | IDW es simple y depende solo de la distancia; Kriging usa la variación espacial de los datos. Se comparan con el RMSE |
| ¿Qué significa el gradiente? | Dirección y rapidez de mayor aumento de la concentración estimada |
| ¿Para qué la integral doble? | Para el promedio sobre el área, no solo sobre las estaciones |
| ¿Cómo protegen las contraseñas? | Se guardan cifradas con bcrypt, nunca en texto |
| ¿Por qué la base de datos no es pública? | Solo el servidor de la API puede conectarse |
| ¿Qué limitaciones tiene? | Pocas estaciones, no modela viento ni relieve en la interpolación, datos de demostración |

## Compartir en Drive

1. Carpeta `Proyecto_AireMonitor` con `1_marketing`, `2_diseno_codigo`, `3_despliegue`.
2. *Compartir* → dar acceso al profesor (o *Cualquier persona con el enlace: Lector*).
3. Abrir el enlace en una ventana de incógnito o con otra cuenta para comprobar que se ve.
4. Revisar las duraciones antes de entregar.
