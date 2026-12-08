"""RF-06.9: exportar el mapa como imagen PNG o documento PDF (dibujado con Pillow)."""
import io
import math
from pathlib import Path

import numpy as np
import reportlab
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

_FUENTES = [Path("C:/Windows/Fonts/arial.ttf"), Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path(reportlab.__file__).parent / "fonts" / "Vera.ttf"]


def _fuente(tam: int):
    for ruta in _FUENTES:
        if ruta.exists():
            return ImageFont.truetype(str(ruta), tam)
    return ImageFont.load_default(tam)


def _rgb(hexa: str):
    return tuple(int(hexa[i:i + 2], 16) for i in (1, 3, 5))


def _periodo(m) -> str:
    f = lambda d: d.strftime("%Y-%m-%d %H:%M") if d else None
    d, h = f(m["desde"]), f(m["hasta"])
    return f"{d or 'inicio'}  a  {h or 'hoy'}"


def mapa_png(m: dict, escala: str = "continua") -> bytes:
    W, H, mapa_w, mapa_h = 1400, 1000, 1060, 800
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    v = np.array([[np.nan if x is None else x for x in fila] for fila in m["valores"]], float)
    pintura = np.full(v.shape + (3,), 255, np.uint8)
    ok = ~np.isnan(v)
    if escala == "niveles":
        for n in m["escala"]["niveles"]:
            sel = ok & (v >= n["desde"]) & (v < (n["hasta"] if n["hasta"] is not None else np.inf))
            pintura[sel] = _rgb(n["color"])
    else:
        colores = np.array([_rgb(c) for c in m["escala"]["continua"]], float)
        lo, hi = m["escala"]["minimo"], m["escala"]["maximo"]
        t = np.clip((np.nan_to_num(v) - lo) / (hi - lo or 1), 0, 1) * (len(colores) - 1)
        for canal in range(3):
            pintura[..., canal][ok] = np.interp(t[ok], np.arange(len(colores)), colores[:, canal]).astype(np.uint8)
    lim = m["limites"]
    ancho = (lim["lon_max"] - lim["lon_min"]) * math.cos(math.radians((lim["lat_min"] + lim["lat_max"]) / 2))
    alto = lim["lat_max"] - lim["lat_min"]
    k = min(mapa_w / ancho, mapa_h / alto)
    w, h = int(ancho * k), int(alto * k)
    x0, y0 = 90 + (mapa_w - w) // 2, 120 + (mapa_h - h) // 2
    img.paste(Image.fromarray(pintura[::-1]).resize((w, h), Image.NEAREST), (x0, y0))
    d.rectangle([x0, y0, x0 + w, y0 + h], outline="#555555", width=2)

    def xy(lat, lon):
        return (x0 + (lon - lim["lon_min"]) / (lim["lon_max"] - lim["lon_min"]) * w,
                y0 + (lim["lat_max"] - lat) / (lim["lat_max"] - lim["lat_min"]) * h)

    if m["poligono"]:
        pts = [xy(*p) for p in m["poligono"]]
        d.line(pts + pts[:1], fill="#222222", width=3)
    chica, media, grande = _fuente(17), _fuente(21), _fuente(30)
    for e in m["estaciones"]:
        if not (lim["lat_min"] <= e["latitud"] <= lim["lat_max"] and lim["lon_min"] <= e["longitud"] <= lim["lon_max"]):
            continue
        x, y = xy(e["latitud"], e["longitud"])
        d.ellipse([x - 8, y - 8, x + 8, y + 8], fill="#111111", outline="white", width=3)
        texto = f"{e['codigo']}: {e['valor']:.1f}"
        caja = d.textbbox((x + 12, y - 11), texto, font=chica)
        if caja[2] > x0 + w:
            caja = d.textbbox((x - 12, y - 11), texto, font=chica, anchor="ra")
        d.rectangle([caja[0] - 4, caja[1] - 3, caja[2] + 4, caja[3] + 3], fill="white", outline="#888888")
        d.text((caja[0], y - 11), texto, fill="#111111", font=chica)
    for i in range(5):
        lon = lim["lon_min"] + (lim["lon_max"] - lim["lon_min"]) * i / 4
        lat = lim["lat_min"] + alto * i / 4
        d.text((x0 + w * i / 4, y0 + h + 8), f"{lon:.3f}°", fill="#444444", font=chica, anchor="ma")
        d.text((x0 - 8, y0 + h - h * i / 4), f"{lat:.3f}°", fill="#444444", font=chica, anchor="rm")

    d.text((40, 28), f"Mapa de concentración estimada — {m['nombre']}", fill="#111111", font=grande)
    metodo = "Kriging ordinario" if m["metodo"] == "kriging" else f"IDW (potencia {m['potencia']:g})"
    zona = f"  |  Zona: {m['zona']}" if m["zona"] else ""
    d.text((40, 72), f"Periodo: {_periodo(m)}  |  {metodo}  |  Valor: {m['agregacion']}{zona}", fill="#444444", font=media)
    lx = 1185
    d.text((lx, 130), "µg/m³", fill="#111111", font=media)
    if escala == "niveles":
        for i, n in enumerate(m["escala"]["niveles"]):
            y = 170 + i * 62
            d.rectangle([lx, y, lx + 34, y + 34], fill=n["color"], outline="#555555")
            rango = f"≥ {n['desde']:g}" if n["hasta"] is None else f"{n['desde']:g} – {n['hasta']:g}"
            d.text((lx + 44, y - 2), n["nombre"], fill="#111111", font=chica)
            d.text((lx + 44, y + 19), rango, fill="#444444", font=chica)
    else:
        colores = [_rgb(c) for c in m["escala"]["continua"]]
        for i in range(360):
            t = (1 - i / 359) * (len(colores) - 1)
            a = min(int(t), len(colores) - 2)
            color = tuple(int(colores[a][c] + (colores[a + 1][c] - colores[a][c]) * (t - a)) for c in range(3))
            d.line([lx, 170 + i, lx + 34, 170 + i], fill=color)
        for i in range(5):
            valor = m["escala"]["minimo"] + (m["escala"]["maximo"] - m["escala"]["minimo"]) * (1 - i / 4)
            d.text((lx + 44, 170 + 359 * i / 4), f"{valor:.1f}", fill="#222222", font=chica, anchor="lm")
    d.ellipse([lx + 9, 560, lx + 25, 576], fill="#111111")
    d.text((lx + 44, 568), "Estación (medido)", fill="#111111", font=chica, anchor="lm")
    d.text((40, 955), m["aviso"] + " Norte hacia arriba.", fill="#8a2a00", font=media)
    salida = io.BytesIO()
    img.save(salida, "PNG")
    return salida.getvalue()


def mapa_pdf(m: dict, escala: str = "continua") -> bytes:
    salida = io.BytesIO()
    pagina = landscape(letter)
    c = canvas.Canvas(salida, pagesize=pagina)
    c.setTitle(f"Mapa de {m['contaminante']}")
    c.drawImage(ImageReader(io.BytesIO(mapa_png(m, escala))), 20, 20, pagina[0] - 40, pagina[1] - 40,
                preserveAspectRatio=True, anchor="c")
    c.showPage()
    c.save()
    return salida.getvalue()
