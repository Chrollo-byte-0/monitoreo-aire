# Requerimientos funcionales y dónde se cumplen

Numeración tomada del documento *Proyecto Sistema de monitoreo de contaminación del aire*.
Sirve también como lista de comprobación para la demostración.

## RF-01 Información geográfica

| RF | Requisito | Dónde verlo |
|---|---|---|
| 01.1 | Latitud y longitud | Geografía → Puntos y elevaciones |
| 01.2 | Elevación en m.s.n.m. | Geografía → Puntos y elevaciones |
| 01.3 | Importar CSV, Excel o geoespacial | Geografía → Importar coordenadas (CSV, XLSX, GeoJSON, KML) |
| 01.4 | Puntos en mapa interactivo | Geografía (mapa superior) |
| 01.5 | Zonas con polígonos | Geografía → Zonas (polígonos) → Dibujar en el mapa |
| 01.6 | Validar coordenadas | Se rechazan valores fuera de rango, el punto (0, 0) y polígonos que se cruzan |
| 01 | Registrar, consultar, modificar y eliminar | Botones *Editar* y *Eliminar* de cada tabla |

## RF-02 Modelos 3D del terreno

| RF | Requisito | Dónde verlo |
|---|---|---|
| 02.1 | Importar DEM | Geografía → Modelos de elevación (.asc, .tif, .hgt, .csv) |
| 02.2 | Procesar elevaciones | Al importar: rellena huecos, valida y remuestrea |
| 02.3 | Generar 3D desde datos topográficos | Terreno 3D → fuente: DEM o puntos topográficos |
| 02.4 | Visualizar en 3D | Terreno 3D |
| 02.5 | Acercar, alejar, rotar, desplazar | Rueda y arrastre sobre el modelo |
| 02.6 | Estaciones sobre el modelo | Terreno 3D (marcadores) |

## RF-03 Estaciones

| RF | Requisito | Dónde verlo |
|---|---|---|
| 03.1 – 03.4 | Registrar con coordenadas, nombre, código, descripción, ubicación y elevación | Estaciones → Registrar estación |
| 03.5 | Historial | Estaciones → Historial |
| 03.6 | Activar o desactivar | Estaciones → Activar / Desactivar |
| 03.7 | Todas en un mapa | Estaciones (mapa superior) |

## RF-04 Concentraciones

| RF | Requisito | Dónde verlo |
|---|---|---|
| 04.1 – 04.3 | PM2.5, PM10, NO₂, SO₂, CO, O₃ | Mediciones → Registrar medición |
| 04.4 – 04.6 | Estación, fecha y hora, unidades (µg/m³, mg/m³, ppm, ppb) | Mismo formulario |
| 04.7 | Captura manual | Mismo formulario |
| 04.8 | Importar CSV o Excel | Mediciones → Importar desde archivo |
| 04.9 | Consultar, editar y corregir | Mediciones → Consultar registros → Corregir |
| 04.10 | Numérico y en rango configurable | Validación al guardar; rangos en Administración |

## RF-05 Meteorología

| RF | Requisito | Dónde verlo |
|---|---|---|
| 05.1 – 05.3 | Temperatura °C, viento (m/s o km/h), dirección (grados o cardinal) | Meteorología → Registrar |
| 05.4 – 05.5 | Estación, fecha y hora | Mismo formulario |
| 05.6 | Historial | Meteorología → tabla y gráficas; Estaciones → Historial |
| 05.7 | Relación con contaminantes | Meteorología → Relación entre clima y contaminación |

## RF-06 Mapas de contaminación

| RF | Requisito | Dónde verlo |
|---|---|---|
| 06.1 – 06.2 | Mapas de partículas y gases | Mapa de contaminación |
| 06.3 | Escalas de color | Escala continua o por niveles |
| 06.4 | Estaciones | Casilla *Estaciones* |
| 06.5 | Elegir contaminante | Filtro *Contaminante* |
| 06.6 | Filtrar por fecha y hora | Filtros *Desde* y *Hasta* |
| 06.7 | IDW y Kriging | Filtro *Método* |
| 06.8 | Superponer en 3D | Terreno 3D → Superponer contaminante |
| 06.9 | Exportar imagen o PDF | Exportar mapa PNG / PDF (administrador y analista) |
| Nota | Distinguir estimado de medido | Aviso, leyenda, valores *Estimado* y *Medido* |

## RF-07 Zonas de mayor concentración

| RF | Requisito | Dónde verlo |
|---|---|---|
| 07.1 | Zonas más elevadas | Mapa → Zonas de mayor concentración |
| 07.2 | Umbrales configurables | Administración → Rangos válidos y umbrales |
| 07.3 | Puntos críticos | Mapa → Puntos críticos (máximos locales) |
| 07.4 | Mapas de calor | Superficie de color con zonas críticas delineadas |
| 07.5 | Máximo, mínimo y promedio | Indicadores del mapa y tabla del Panel |
| 07.6 | Estaciones con mayores registros | Panel |
| 07.7 | Reportes de zonas por contaminante | Reportes → Zonas de mayor concentración |

## RF-08 Comparación temporal

| RF | Requisito | Dónde verlo |
|---|---|---|
| 08.1 | Por día, semana, mes o año | Análisis temporal → Mediciones por día, semana, mes o año |
| 08.2 | Comparar dos o más fechas | Análisis temporal → Comparación entre fechas (2 a 5) |

## RF-09 Reportes

| RF | Requisito | Dónde verlo |
|---|---|---|
| 09.1 | Por contaminante | Reportes (PDF o Excel) |
| 09.2 | Por estación | Reportes (PDF o Excel) |

## RF-10 Administración y seguridad

| RF | Requisito | Dónde verlo |
|---|---|---|
| 10.1 | Inicio y cierre de sesión | Pantalla de acceso y botón *Cerrar sesión* |
| 10.2 | Usuarios y contraseñas | Administración; *Mi cuenta* para cambiar la propia |
| 10.3 | Roles y permisos | Administración → Roles y permisos |

Los roles y sus permisos son fijos (cuatro, los del documento); el administrador asigna un rol a cada usuario.

## Extras (no los pide el documento)

Vectores gradiente ∇C, integral doble y promedio por área, error de validación cruzada, pendiente del terreno y bloqueo temporal tras 5 intentos fallidos de acceso.
