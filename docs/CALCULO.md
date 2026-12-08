# El cálculo de varias variables del sistema

El sistema trabaja con dos funciones de dos variables:

- **C(x, y)**: concentración de un contaminante (µg/m³) en el punto (x, y).
- **h(x, y)**: elevación del terreno (m.s.n.m.).

Solo se conoce C en las estaciones. En los demás puntos se **estima**.

## 1. De grados a kilómetros

Para medir distancias en la zona de estudio se usa una proyección local alrededor del centro (lat₀, lon₀):

```
x = (lon − lon₀) · 111.320 · cos(lat₀)      [km]
y = (lat − lat₀) · 110.574                  [km]
```

Es una buena aproximación para una región pequeña.

## 2. Unidades

Los gases pueden capturarse en ppm o ppb. Todo se convierte a µg/m³ (a 25 °C y 1 atm):

```
µg/m³ = ppm · M · 1000 / 24.45        M = masa molar (g/mol)
```

Ejemplo: 0.02 ppm de NO₂ (M = 46.0055) = **37.63 µg/m³**.

## 3. Interpolación IDW (distancia inversa)

```
C(P) = Σ wᵢ Cᵢ / Σ wᵢ          wᵢ = 1 / dᵢᵖ
```

dᵢ es la distancia de P a la estación i y p la potencia (2 por defecto). Si P coincide con una estación, se toma su valor medido.

**Ejemplo a mano** (sirve para el video). Estaciones A(0, 0) = 20, B(4, 0) = 40, C(0, 3) = 60. Se estima en P(4, 3) con p = 2:

| Estación | dᵢ | wᵢ = 1/dᵢ² | wᵢ · Cᵢ |
|---|---|---|---|
| A | 5 | 0.0400 | 0.800 |
| B | 3 | 0.1111 | 4.444 |
| C | 4 | 0.0625 | 3.750 |
| **Suma** | | **0.2136** | **8.994** |

C(P) = 8.994 / 0.2136 = **42.11 µg/m³**. La estación más cercana (B) es la que más pesa.

## 4. Kriging ordinario

Usa cómo varían los datos con la distancia. Primero el **variograma experimental**, para pares de estaciones separadas una distancia h:

```
γ(h) = promedio de  ½ (Cᵢ − Cⱼ)²
```

Se ajusta un modelo **esférico** o **exponencial** (parámetros: pepita, meseta y alcance) buscando en una malla de valores el menor error cuadrático ponderado. Los pesos salen de un sistema lineal:

```
| Γ   1 | | w |   | γ₀ |
| 1ᵀ  0 | | μ | = | 1  |          C(P) = Σ wᵢ Cᵢ
```

La condición Σwᵢ = 1 entra con el multiplicador de Lagrange μ: es una **optimización con restricción**. Además se obtiene la varianza de la estimación, σ² = Σ wᵢ γ₀ᵢ + μ.

Con pocas estaciones el variograma es poco confiable; hay que decirlo al comparar métodos.

## 5. ¿Qué tan buena es la estimación?

**Validación dejando una estación fuera:** se oculta una estación, se estima su valor con las demás y se repite con todas.

```
RMSE = √( (1/n) Σ (C_estimada − C_medida)² )
```

Cuanto menor, mejor. En el mapa se puede comparar IDW contra Kriging.

## 6. Gradiente ∇C (derivadas parciales)

```
∇C = (∂C/∂x, ∂C/∂y)
```

En la malla se aproxima con diferencias centrales:

```
∂C/∂x ≈ ( C(x + Δx, y) − C(x − Δx, y) ) / (2Δx)
∂C/∂y ≈ ( C(x, y + Δy) − C(x, y − Δy) ) / (2Δy)
```

(en los bordes, diferencias de un solo lado). ∇C apunta hacia donde la concentración **aumenta más rápido**; |∇C| indica cuánto (µg/m³ por km). En el mapa: casilla *Vectores gradiente ∇C*.

Ojo: ∇C describe la forma de la superficie estimada, **no** la dirección en la que se mueve el aire.

## 7. Integral doble y valor promedio

```
I = ∬_R C(x, y) dA ≈ Σ C(xᵢ, yⱼ) Δx Δy          (suma de Riemann, punto medio)

C_promedio = I / A          A = área de R
```

Solo se suman las celdas cuyo centro queda dentro del polígono de la zona. Es mejor que promediar las estaciones porque **toma en cuenta el espacio**: cada lugar pesa según su área.

## 8. Máximos, puntos críticos y zonas críticas

- **Máximo local:** una celda interior mayor que sus 8 vecinas. En esos puntos ∇C ≈ 0 (se muestran hasta 5).
- **Zona crítica:** conjunto de celdas contiguas con C ≥ umbral (moderado, malo o muy malo). Se calcula su área, máximo, promedio y estación más cercana.
- **Zonas de mayor concentración:** el 10 % de celdas con valores más altos (percentil 90).

## 9. Área de una zona (fórmula de Gauss)

```
A = ½ | Σ (xᵢ yᵢ₊₁ − xᵢ₊₁ yᵢ) |
```

## 10. Terreno

El relieve es la superficie z = h(x, y). La **pendiente** es la magnitud de su gradiente:

```
pendiente (%) = |∇h| · 100 = 100 · √( (∂h/∂x)² + (∂h/∂y)² )
```

Si solo hay puntos topográficos sueltos, la malla de h se genera con IDW.
En la vista 3D la altura es h(x, y) y el **color** es C(x, y): dos funciones sobre el mismo dominio.

## 11. Clima y contaminación

Se emparejan mediciones y clima de la misma estación y hora, y se calcula la correlación de Pearson r y la recta de mínimos cuadrados. La recta minimiza E(m, b) = Σ (yᵢ − m xᵢ − b)², lo que se resuelve con ∂E/∂m = 0 y ∂E/∂b = 0. **Correlación no implica causa.** La dirección del viento es un ángulo (0° = 360°), así que para ella solo se muestra la dispersión.

## Dónde está en el código

| Tema | Archivo |
|---|---|
| IDW, Kriging, variograma, RMSE | `backend/app/services/interpolation.py` |
| Gradiente, integral, máximos, zonas críticas | `backend/app/services/surface.py` |
| Proyección, área, punto en polígono | `backend/app/services/geometry.py` |
| Pendiente del terreno | `backend/app/routers/maps.py` |
| Unidades | `backend/app/services/units.py` |
| Correlación | `backend/app/routers/analysis.py` |
