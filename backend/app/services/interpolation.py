"""Interpolación espacial: IDW y Kriging ordinario (implementados con NumPy)."""
import numpy as np


def idw(xy: np.ndarray, z: np.ndarray, destino: np.ndarray, potencia: float = 2.0) -> np.ndarray:
    """z(p) = Σ wᵢ zᵢ / Σ wᵢ   con   wᵢ = 1 / dᵢ^potencia"""
    d = np.linalg.norm(destino[:, None, :] - xy[None, :, :], axis=2)
    exactos = d < 1e-9
    w = 1.0 / np.maximum(d, 1e-9) ** potencia
    resultado = (w @ z) / w.sum(axis=1)
    filas = exactos.any(axis=1)
    resultado[filas] = z[exactos[filas].argmax(axis=1)]
    return resultado


def _modelo(h, tipo: str, pepita: float, meseta: float, alcance: float):
    """Modelos de variograma. γ(0) = 0."""
    h = np.asarray(h, float)
    if tipo == "esferico":
        r = np.minimum(h / alcance, 1.0)
        g = pepita + (meseta - pepita) * (1.5 * r - 0.5 * r ** 3)
    else:  # exponencial
        g = pepita + (meseta - pepita) * (1 - np.exp(-3 * h / alcance))
    return np.where(h <= 1e-9, 0.0, g)


def ajustar_variograma(xy: np.ndarray, z: np.ndarray) -> dict:
    """Variograma experimental y ajuste por mínimos cuadrados ponderados (búsqueda en malla)."""
    i, j = np.triu_indices(len(z), 1)
    h = np.linalg.norm(xy[i] - xy[j], axis=1)
    g = 0.5 * (z[i] - z[j]) ** 2
    clases = max(3, min(8, len(h) // 3))
    bordes = np.linspace(0, h.max() * 1.000001, clases + 1)
    centros, gammas, pesos = [], [], []
    for a, b in zip(bordes[:-1], bordes[1:]):
        m = (h >= a) & (h < b)
        if m.any():
            centros.append(h[m].mean())
            gammas.append(g[m].mean())
            pesos.append(m.sum())
    centros, gammas, pesos = map(np.array, (centros, gammas, pesos))
    varianza = max(float(np.var(z)), 1e-9)
    mejor = None
    for tipo in ("esferico", "exponencial"):
        for alcance in np.linspace(0.25, 1.5, 11) * h.max():
            for meseta in np.array([0.75, 1.0, 1.25, 1.5]) * varianza:
                for fraccion in (0.0, 0.05, 0.15, 0.3):
                    pepita = fraccion * meseta
                    error = float(np.sum(pesos * (_modelo(centros, tipo, pepita, meseta, alcance) - gammas) ** 2))
                    if mejor is None or error < mejor["error"]:
                        mejor = {"modelo": tipo, "pepita": float(pepita), "meseta": float(meseta),
                                 "alcance_km": float(alcance), "error": error}
    mejor.pop("error")
    return mejor


def kriging(xy: np.ndarray, z: np.ndarray, destino: np.ndarray, variograma: dict | None = None):
    """Kriging ordinario. Devuelve (estimación, desviación estándar de kriging, variograma).

    Se resuelve [Γ 1; 1ᵀ 0] [w; μ] = [γ₀; 1]  y  z* = Σ wᵢ zᵢ
    """
    if np.ptp(z) < 1e-9:
        return np.full(len(destino), z[0]), np.zeros(len(destino)), None
    v = variograma or ajustar_variograma(xy, z)
    args = (v["modelo"], v["pepita"], v["meseta"], v["alcance_km"])
    n = len(z)
    a = np.ones((n + 1, n + 1))
    a[:n, :n] = _modelo(np.linalg.norm(xy[:, None, :] - xy[None, :, :], axis=2), *args)
    a[n, n] = 0
    b = np.ones((n + 1, len(destino)))
    b[:n, :] = _modelo(np.linalg.norm(xy[:, None, :] - destino[None, :, :], axis=2), *args)
    try:
        sol = np.linalg.solve(a, b)
    except np.linalg.LinAlgError:
        sol = np.linalg.lstsq(a, b, rcond=None)[0]
    estimado = sol[:n].T @ z
    varianza = np.sum(sol * b, axis=0)
    return estimado, np.sqrt(np.maximum(varianza, 0)), v


def interpolar(metodo: str, xy, z, destino, potencia: float = 2.0):
    if metodo == "kriging":
        return kriging(xy, z, destino)
    return idw(xy, z, destino, potencia), None, None


def validacion_cruzada(metodo: str, xy: np.ndarray, z: np.ndarray, potencia: float = 2.0) -> float | None:
    """Dejar-uno-fuera: estima cada estación con las demás y devuelve el error RMSE."""
    if len(z) < 4:
        return None
    errores = []
    for k in range(len(z)):
        m = np.arange(len(z)) != k
        estimado = interpolar(metodo, xy[m], z[m], xy[k:k + 1], potencia)[0][0]
        errores.append(estimado - z[k])
    return float(np.sqrt(np.mean(np.square(errores))))
