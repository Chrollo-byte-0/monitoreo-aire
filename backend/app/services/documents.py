"""RF-09 y RF-07.7: reportes en PDF y Excel a partir de secciones de tablas."""
import io
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

import reportlab
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

# No todas las fuentes tienen subíndices
_SIN_SUBINDICES = str.maketrans("₂₃", "23")


def _registrar_fuentes() -> None:
    """Incrusta una fuente TrueType (Windows, Linux o la incluida en ReportLab) para ver bien µ, ³ y ≥."""
    windows = Path("C:/Windows/Fonts")
    linux = Path("/usr/share/fonts/truetype/dejavu")
    propia = Path(reportlab.__file__).parent / "fonts"
    for normal, negrita in ((windows / "arial.ttf", windows / "arialbd.ttf"),
                            (linux / "DejaVuSans.ttf", linux / "DejaVuSans-Bold.ttf"),
                            (propia / "Vera.ttf", propia / "VeraBd.ttf")):
        if normal.exists() and negrita.exists():
            pdfmetrics.registerFont(TTFont("Reporte", str(normal)))
            pdfmetrics.registerFont(TTFont("Reporte-Negrita", str(negrita)))
            return


_registrar_fuentes()


def _texto(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:,.2f}"
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M")
    return str(v).translate(_SIN_SUBINDICES)


def pdf(titulo: str, subtitulos: list[str], secciones: list[dict]) -> bytes:
    salida = io.BytesIO()
    doc = SimpleDocTemplate(salida, pagesize=landscape(letter), title=titulo.translate(_SIN_SUBINDICES),
                            leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
    estilos = getSampleStyleSheet()
    for nombre in ("Normal", "BodyText", "Italic"):
        estilos[nombre].fontName = "Reporte"
    for nombre in ("Title", "Heading2"):
        estilos[nombre].fontName = "Reporte-Negrita"
    celda = estilos["BodyText"].clone("celda", fontSize=8, leading=10)
    cabeza = celda.clone("cabeza", textColor=colors.white, fontName="Reporte-Negrita")
    p = lambda v, e: Paragraph(escape(_texto(v)), e)
    historia = [p(titulo, estilos["Title"])]
    historia += [p(s, estilos["Normal"]) for s in subtitulos]
    historia.append(p(f"Generado: {datetime.now():%Y-%m-%d %H:%M}", estilos["Normal"]))
    for s in secciones:
        historia += [Spacer(1, 12), p(s["titulo"], estilos["Heading2"])]
        if not s["filas"]:
            historia.append(p("Sin datos para los filtros elegidos.", estilos["Normal"]))
            continue
        datos = [[p(c, cabeza) for c in s["columnas"]]] + [[p(v, celda) for v in f] for f in s["filas"][:1500]]
        tabla = Table(datos, repeatRows=1, colWidths=[doc.width / len(s["columnas"])] * len(s["columnas"]))
        tabla.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17466b")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f0f4f7")]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c3ccd3")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        historia.append(tabla)
        if len(s["filas"]) > 1500:
            historia.append(p(f"Se muestran 1500 de {len(s['filas'])} registros. El Excel incluye todos.",
                              estilos["Italic"]))
    doc.build(historia)
    return salida.getvalue()


def excel(titulo: str, subtitulos: list[str], secciones: list[dict]) -> bytes:
    libro = Workbook()
    libro.remove(libro.active)
    for s in secciones:
        hoja = libro.create_sheet(s["titulo"][:31])
        hoja.append([titulo])
        hoja["A1"].font = Font(bold=True, size=14)
        for t in subtitulos:
            hoja.append([t])
        hoja.append([])
        hoja.append(s["columnas"])
        fila_cabeza = hoja.max_row
        for celda in hoja[fila_cabeza]:
            celda.font = Font(bold=True, color="FFFFFF")
            celda.fill = PatternFill("solid", fgColor="17466B")
            celda.alignment = Alignment(wrap_text=True, vertical="top")
        for f in s["filas"]:
            hoja.append(list(f))
            for celda in hoja[hoja.max_row]:
                if isinstance(celda.value, str):
                    celda.data_type = "s"  # el texto del usuario nunca se interpreta como fórmula
                elif isinstance(celda.value, float):
                    celda.number_format = "#,##0.00"
                elif isinstance(celda.value, datetime):
                    celda.number_format = "yyyy-mm-dd hh:mm"
        hoja.freeze_panes = hoja.cell(fila_cabeza + 1, 1)
        for i in range(1, len(s["columnas"]) + 1):
            hoja.column_dimensions[get_column_letter(i)].width = 20
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()
