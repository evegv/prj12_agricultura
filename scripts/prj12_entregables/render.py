# -*- coding: utf-8 -*-
"""Renderizado: Markdown -> DOCX/PDF, diagramas -> MMDD/SVG/PDF/PNG, datos -> XLSX."""
from __future__ import annotations

import html
import re
import zipfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
matplotlib.rcParams["svg.fonttype"] = "none"  # conserva texto editable en SVG
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (HRFlowable, Image, PageBreak, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from contenido import DIAGRAMAS

FUENTES = Path(r"C:\Windows\Fonts")
_NOMBRES = {"Arial": "arial.ttf", "Arial-Bold": "arialbd.ttf",
            "Arial-Italic": "ariali.ttf", "Arial-BoldItalic": "arialbi.ttf"}
_registradas = False


def _registrar_fuentes():
    global _registradas
    if _registradas:
        return
    for nombre, archivo in _NOMBRES.items():
        pdfmetrics.registerFont(TTFont(nombre, str(FUENTES / archivo)))
    pdfmetrics.registerFontFamily("Arial", normal="Arial", bold="Arial-Bold",
                                  italic="Arial-Italic", boldItalic="Arial-BoldItalic")
    _registradas = True


# ---------------------------------------------------------------------------
# Analizador Markdown mínimo
# ---------------------------------------------------------------------------

TOKEN = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`|\[[^\]]+\]\([^)]+\))")
LISTA = re.compile(r"^\s*([-*]|\d+\.)\s+(.*)$")


def inline(texto: str) -> list[tuple[str, bool, bool, bool]]:
    """Devuelve fragmentos (texto, negrita, cursiva, código)."""
    salida = []
    for parte in TOKEN.split(texto):
        if not parte:
            continue
        if parte.startswith("**") and parte.endswith("**") and len(parte) > 4:
            salida.append((parte[2:-2], True, False, False))
        elif parte.startswith("`") and parte.endswith("`") and len(parte) > 2:
            salida.append((parte[1:-1], False, False, True))
        elif parte.startswith("*") and parte.endswith("*") and len(parte) > 2:
            salida.append((parte[1:-1], False, True, False))
        elif parte.startswith("["):
            m = re.match(r"\[([^\]]+)\]\(([^)]+)\)", parte)
            salida.append((m.group(1) if m else parte, False, False, False))
        else:
            salida.append((parte, False, False, False))
    return salida


def parsear(texto: str):
    lineas = texto.splitlines()
    bloques = []
    i = 0
    while i < len(lineas):
        cruda = lineas[i]
        linea = cruda.strip()
        if not linea:
            i += 1
            continue
        if linea.startswith("```"):
            i += 1
            codigo = []
            while i < len(lineas) and not lineas[i].strip().startswith("```"):
                codigo.append(lineas[i])
                i += 1
            i += 1
            bloques.append(("code", "\n".join(codigo)))
            continue
        m_img = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)\s*$", linea)
        if m_img:
            bloques.append(("img", (m_img.group(1), m_img.group(2))))
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", linea)
        if m:
            bloques.append(("h", (len(m.group(1)), m.group(2).strip())))
            i += 1
            continue
        if linea in ("---", "***", "___"):
            bloques.append(("hr", None))
            i += 1
            continue
        if linea.startswith(">"):
            citas = []
            while i < len(lineas) and lineas[i].strip().startswith(">"):
                citas.append(lineas[i].strip().lstrip(">").strip())
                i += 1
            bloques.append(("quote", " ".join(citas)))
            continue
        if linea.startswith("|") and i + 1 < len(lineas) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lineas[i + 1]):
            filas = []

            def celdas(f):
                return [c.strip() for c in f.strip().strip("|").split("|")]

            cabecera = celdas(linea)
            i += 2
            while i < len(lineas) and lineas[i].strip().startswith("|"):
                filas.append(celdas(lineas[i]))
                i += 1
            bloques.append(("table", [cabecera, *filas]))
            continue
        if LISTA.match(linea):
            items = []
            while i < len(lineas):
                m = LISTA.match(lineas[i])
                if not m:
                    break
                items.append(m.group(2))
                i += 1
            bloques.append(("list", items))
            continue
        parrafo = [linea]
        i += 1
        while i < len(lineas):
            s = lineas[i].strip()
            if (not s or s.startswith(("```", "#", ">", "|", "---", "![")) or LISTA.match(s)):
                break
            parrafo.append(s)
            i += 1
        bloques.append(("p", " ".join(parrafo)))
    return bloques


# ---------------------------------------------------------------------------
# PDF (ReportLab)
# ---------------------------------------------------------------------------

def _rl_texto(texto: str, tam: float = 9.5, color="#222222") -> str:
    piezas = []
    for frag, negrita, cursiva, codigo in inline(texto):
        esc = html.escape(frag).replace("\n", "<br/>")
        if codigo:
            esc = f'<font face="Courier" size="{tam - 0.5}">{esc}</font>'
        if negrita:
            esc = f"<b>{esc}</b>"
        if cursiva:
            esc = f"<i>{esc}</i>"
        piezas.append(esc)
    return f'<font color="{color}">' + "".join(piezas) + "</font>"


def pdf_desde_markdown(ruta: Path, titulo: str, landscape_mode: bool = False,
                       fuente: Path | None = None) -> None:
    _registrar_fuentes()
    fuente = fuente or ruta
    base = fuente.parent
    pagina = landscape(A4) if landscape_mode else A4
    margen = 1.6 * cm if landscape_mode else 2.0 * cm
    doc = SimpleDocTemplate(str(ruta), pagesize=pagina,
                            leftMargin=margen, rightMargin=margen,
                            topMargin=1.7 * cm, bottomMargin=1.7 * cm,
                            title=titulo, author="Elaboración propia")
    ancho = pagina[0] - 2 * margen
    estilos = {
        "h1": ParagraphStyle("h1", fontName="Arial-Bold", fontSize=17, leading=21,
                             textColor=colors.HexColor("#1F4E79"), spaceBefore=12, spaceAfter=8),
        "h2": ParagraphStyle("h2", fontName="Arial-Bold", fontSize=13.5, leading=17,
                             textColor=colors.HexColor("#1F4E79"), spaceBefore=14, spaceAfter=6),
        "h3": ParagraphStyle("h3", fontName="Arial-Bold", fontSize=11, leading=14,
                             textColor=colors.HexColor("#2E74B5"), spaceBefore=10, spaceAfter=5),
        "h4": ParagraphStyle("h4", fontName="Arial-Bold", fontSize=9.8, leading=12,
                             textColor=colors.HexColor("#2E74B5"), spaceBefore=8, spaceAfter=4),
        "p": ParagraphStyle("p", fontName="Arial", fontSize=9.5, leading=13.5,
                            alignment=TA_JUSTIFY, spaceAfter=6),
        "q": ParagraphStyle("q", fontName="Arial", fontSize=9, leading=12.5,
                            alignment=TA_JUSTIFY, textColor=colors.HexColor("#555555"),
                            leftIndent=12, rightIndent=12, spaceAfter=7),
        "li": ParagraphStyle("li", fontName="Arial", fontSize=9.3, leading=13,
                             leftIndent=14, bulletIndent=3, spaceAfter=2.5),
        "code": ParagraphStyle("code", fontName="Courier", fontSize=7.6, leading=9.6,
                               backColor=colors.HexColor("#F2F2F2"), leftIndent=6, spaceAfter=6),
        "cell": ParagraphStyle("cell", fontName="Arial", fontSize=7.2, leading=9),
        "cellh": ParagraphStyle("cellh", fontName="Arial-Bold", fontSize=7.2, leading=9,
                                textColor=colors.HexColor("#1F4E79")),
        "cap": ParagraphStyle("cap", fontName="Arial-Bold", fontSize=8.5, leading=11,
                              alignment=TA_CENTER, textColor=colors.HexColor("#1F4E79"),
                              spaceBefore=3, spaceAfter=8),
    }
    historia = []
    for tipo, valor in parsear(fuente.read_text(encoding="utf-8")):
        if tipo == "h":
            nivel = min(valor[0], 4)
            historia.append(Paragraph(_rl_texto(valor[1], 13), estilos[f"h{nivel}"]))
            if valor[0] == 1:
                historia.append(Spacer(1, 4))
        elif tipo == "p":
            historia.append(Paragraph(_rl_texto(valor), estilos["p"]))
        elif tipo == "quote":
            historia.append(Paragraph(_rl_texto(valor, 9, "#555555"), estilos["q"]))
        elif tipo == "list":
            for item in valor:
                historia.append(Paragraph("• " + _rl_texto(item, 9.3), estilos["li"]))
            historia.append(Spacer(1, 4))
        elif tipo == "code":
            historia.append(Preformatted(valor, estilos["code"]))
        elif tipo == "hr":
            historia.append(HRFlowable(width="100%", thickness=0.6,
                                       color=colors.HexColor("#B4C6E7"), spaceBefore=4, spaceAfter=6))
        elif tipo == "img":
            alt, ruta_rel = valor
            imagen = base / ruta_rel
            if imagen.exists():
                img = Image(str(imagen))
                max_alto = 11.5 * cm
                escala = min(ancho / img.drawWidth, max_alto / img.drawHeight, 1.0)
                img.drawWidth *= escala
                img.drawHeight *= escala
                historia.append(img)
                if alt:
                    historia.append(Paragraph(html.escape(alt), estilos["cap"]))
            else:
                historia.append(Paragraph(
                    _rl_texto(f"**[Imagen no disponible: {ruta_rel}]**"), estilos["p"]))
        elif tipo == "table":
            cab, *filas = valor
            ncols = max(len(cab), 1)
            pesos = []
            for c in range(ncols):
                largo = max([len(fila[c]) if c < len(fila) else 0 for fila in [cab, *filas]] or [8])
                pesos.append(min(max(largo, 8), 42))
            total = sum(pesos)
            anchos = [ancho * p / total for p in pesos]
            datos = [[Paragraph(_rl_texto(c, 7.2), estilos["cellh"]) for c in cab]]
            for fila in filas:
                datos.append([Paragraph(_rl_texto(fila[c] if c < len(fila) else "", 7.2), estilos["cell"])
                              for c in range(ncols)])
            tabla = Table(datos, colWidths=anchos, repeatRows=1, hAlign="LEFT")
            tabla.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDEBF7")),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#9FBAD3")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7FAFD")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]))
            historia.append(tabla)
            historia.append(Spacer(1, 7))

    def pie(canvas, docu):
        canvas.saveState()
        canvas.setFont("Arial", 7.5)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawString(margen, 0.9 * cm, "PRJ-12 · Elaboración propia · evidencia verificable")
        canvas.drawRightString(pagina[0] - margen, 0.9 * cm, f"Página {docu.page}")
        canvas.restoreState()

    doc.build(historia, onFirstPage=pie, onLaterPages=pie)


# ---------------------------------------------------------------------------
# DOCX
# ---------------------------------------------------------------------------

def _sombrear(celda, color_hex: str):
    tc_pr = celda._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), color_hex)
    tc_pr.append(shd)


def _anadir_runs(parrafo, texto: str, base_bold=False, base_size=9.5):
    for frag, negrita, cursiva, codigo in inline(texto):
        run = parrafo.add_run(frag)
        run.bold = base_bold or negrita
        run.italic = cursiva
        run.font.name = "Consolas" if codigo else "Arial"
        run.font.size = Pt(base_size - (0.7 if codigo else 0))
        if codigo:
            run.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)


def docx_desde_markdown(ruta: Path, titulo: str, landscape_mode: bool = False,
                        fuente: Path | None = None) -> None:
    fuente = fuente or ruta
    base = fuente.parent
    doc = Document()
    sec = doc.sections[0]
    if landscape_mode:
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = sec.page_height, sec.page_width
        sec.left_margin = sec.right_margin = Cm(1.6)
    else:
        sec.left_margin = sec.right_margin = Cm(2.0)
    sec.top_margin = sec.bottom_margin = Cm(1.7)
    normal = doc.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(9.5)
    normal.paragraph_format.space_after = Pt(6)

    for tipo, valor in parsear(fuente.read_text(encoding="utf-8")):
        if tipo == "h":
            nivel = min(valor[0], 4)
            p = doc.add_heading(level=nivel)
            _anadir_runs(p, valor[1], base_bold=True, base_size=16 if nivel == 1 else 12)
            for run in p.runs:
                run.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
        elif tipo in ("p", "quote"):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            if tipo == "quote":
                p.paragraph_format.left_indent = Cm(0.5)
                p.paragraph_format.right_indent = Cm(0.5)
            _anadir_runs(p, valor, base_size=9 if tipo == "quote" else 9.5)
        elif tipo == "list":
            for item in valor:
                p = doc.add_paragraph(style="List Bullet")
                _anadir_runs(p, item, base_size=9.3)
        elif tipo == "code":
            p = doc.add_paragraph()
            run = p.add_run(valor)
            run.font.name = "Consolas"
            run.font.size = Pt(8)
        elif tipo == "hr":
            doc.add_paragraph("_" * 60)
        elif tipo == "img":
            alt, ruta_rel = valor
            imagen = base / ruta_rel
            if imagen.exists():
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                ancho_util = sec.page_width - sec.left_margin - sec.right_margin
                p.add_run().add_picture(str(imagen), width=min(Cm(22), ancho_util))
                if alt:
                    cap = doc.add_paragraph()
                    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    run = cap.add_run(alt)
                    run.bold = True
                    run.font.name = "Arial"
                    run.font.size = Pt(8.5)
                    run.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
            else:
                p = doc.add_paragraph()
                _anadir_runs(p, f"[Imagen no disponible: {ruta_rel}]", base_bold=True)
        elif tipo == "table":
            cab, *filas = valor
            tabla = doc.add_table(rows=1, cols=len(cab))
            tabla.style = "Table Grid"
            tabla.autofit = True
            for j, texto in enumerate(cab):
                celda = tabla.rows[0].cells[j]
                celda.text = ""
                _anadir_runs(celda.paragraphs[0], texto, base_bold=True, base_size=8)
                _sombrear(celda, "DDEBF7")
            for fila in filas:
                celdas = tabla.add_row().cells
                for j in range(len(cab)):
                    celdas[j].text = ""
                    _anadir_runs(celdas[j].paragraphs[0], fila[j] if j < len(fila) else "", base_size=7.8)
            doc.add_paragraph()
    doc.save(ruta)


# ---------------------------------------------------------------------------
# Diagramas
# ---------------------------------------------------------------------------

def diagrama_mermaid(d) -> str:
    lineas = ["flowchart LR"]
    for n in d["nodos"]:
        cuerpo = "<br/>".join(n.cuerpo.replace("\n", "|").split("|"))
        lineas.append(f'    {n.codigo}["{n.titulo}<br/>{cuerpo}"]')
    for arista in d["aristas"]:
        if arista.retro:
            lineas.append(f'    {arista.origen} -. "{arista.etiqueta or "retroalimentación"}" .-> {arista.destino}')
        else:
            lineas.append(f"    {arista.origen} --> {arista.destino}")
    return "\n".join(lineas) + "\n"


def diagrama_mermaid_formas(d, formas: dict[str, str] | None = None) -> str:
    """Mermaid LR con paralelogramos (E/S), rombos (decisión) y rectángulos (proceso)."""
    formas = formas or {}
    lineas = ["flowchart LR"]
    for n in d["nodos"]:
        cuerpo = "<br/>".join(n.cuerpo.replace("\n", "|").split("|"))
        texto = f"{n.titulo}<br/>{cuerpo}"
        forma = formas.get(n.codigo, "proceso")
        if forma == "entrada":
            lineas.append(f'    {n.codigo}[/"{texto}"/]')
        elif forma == "decision":
            lineas.append(f'    {n.codigo}{{"{texto}"}}')
        else:
            lineas.append(f'    {n.codigo}["{texto}"]')
    for arista in d["aristas"]:
        if arista.retro:
            lineas.append(f'    {arista.origen} -. "{arista.etiqueta or "retroalimentación"}" .-> {arista.destino}')
        else:
            lineas.append(f"    {arista.origen} --> {arista.destino}")
    return "\n".join(lineas) + "\n"


def diagrama_imagenes(d, destino: Path, formas: dict[str, str] | None = None,
                      nombre: str | None = None) -> None:
    """Dibuja el diagrama. `formas` permite paralelogramos, rombos y rectángulos."""
    formas = formas or {}
    nombre = nombre or d["clave"]
    filas = d["filas"]
    nr, nc = len(filas), d["cols"]
    indice = {n.codigo: n for n in d["nodos"]}
    pos: dict[str, tuple[float, float, float, float]] = {}
    total_y = nr * 16 + 10
    margen, separacion = 2.0, 2.4
    ancho = (100 - 2 * margen - (nc - 1) * separacion) / nc
    alto = 12.0
    for r, fila in enumerate(filas):
        y = total_y - 6 - (r + 1) * 16
        for c, codigo in enumerate(fila):
            x = margen + c * (ancho + separacion)
            pos[codigo] = (x, y, ancho, alto)

    figsize = (max(15.5, nc * 3.85), max(5.6, nr * 2.85))
    fig, ax = plt.subplots(figsize=figsize, dpi=300)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, total_y)
    ax.axis("off")
    colores = ["#DDEBF7", "#E2F0D9", "#FFF2CC", "#FCE4D6", "#E4DFEC"]

    for r, fila in enumerate(filas):
        for c, codigo in enumerate(fila):
            n = indice[codigo]
            x, y, w, h = pos[codigo]
            forma = formas.get(codigo, "proceso")
            relleno = colores[r % len(colores)]
            if forma == "entrada":
                sesgo = 1.8
                verts = [(x + sesgo, y), (x + w, y), (x + w - sesgo, y + h), (x, y + h)]
                ax.add_patch(Polygon(verts, closed=True, linewidth=1.15,
                                     edgecolor="#1F4E79", facecolor=relleno))
            elif forma == "decision":
                verts = [(x + w / 2, y + h), (x + w, y + h / 2),
                         (x + w / 2, y), (x, y + h / 2)]
                ax.add_patch(Polygon(verts, closed=True, linewidth=1.15,
                                     edgecolor="#7F6000", facecolor="#FFF2CC"))
            else:
                ax.add_patch(FancyBboxPatch(
                    (x, y), w, h, boxstyle="round,pad=0.35,rounding_size=0.9",
                    linewidth=1.15, edgecolor="#1F4E79", facecolor=relleno,
                ))
            if forma == "decision":
                tam_titulo, tam_cuerpo = 7.0, 5.8
            elif forma == "entrada":
                tam_titulo, tam_cuerpo = 8.4, 6.4
            else:
                tam_titulo, tam_cuerpo = (9.2, 7.1) if nc <= 4 else (8.0, 6.4)
            ax.text(x + w / 2, y + h - 2.5, n.titulo, ha="center", va="center",
                    fontsize=tam_titulo, fontweight="bold", color="#1F4E79")
            ax.text(x + 0.8, y + h - 0.95, n.codigo, ha="left", va="center",
                    fontsize=6.6, color="#666666")
            ax.text(x + w / 2, y + h / 2 - 1.4, n.cuerpo, ha="center", va="center",
                    fontsize=tam_cuerpo, color="#222222", linespacing=1.45)

    for arista in d["aristas"]:
        if arista.origen not in pos or arista.destino not in pos:
            continue
        ox, oy, ow, oh = pos[arista.origen]
        dx, dy, dw, dh = pos[arista.destino]
        if arista.retro:
            inicio = (ox + ow / 2, oy - 0.3)
            fin = (dx + dw / 2, dy - 0.3)
            estilo = "arc3,rad=0.35"
            grosor, color, ls, tamano = 1.0, "#7F7F7F", "dashed", 9
        elif oy == dy and dx > ox:
            inicio = (ox + ow + 0.15, oy + oh / 2)
            fin = (dx - 0.15, dy + dh / 2)
            estilo, grosor, color, ls, tamano = "arc3", 1.25, "#1F4E79", "solid", 13
        else:
            inicio = (ox + ow / 2, oy - 0.15)
            fin = (dx + dw / 2, dy + dh + 0.15)
            estilo, grosor, color, ls, tamano = "arc3,rad=0.22", 1.15, "#1F4E79", "solid", 12
        ax.add_patch(FancyArrowPatch(
            inicio, fin, arrowstyle="-|>", mutation_scale=tamano, linewidth=grosor,
            linestyle=ls, color=color, connectionstyle=estilo,
        ))
        if arista.etiqueta:
            ax.text((inicio[0] + fin[0]) / 2, (inicio[1] + fin[1]) / 2 + 1.0,
                    arista.etiqueta, ha="center", va="center", fontsize=6.2, color="#666666")

    ax.text(50, 1.6, d["nota"], ha="center", va="center", fontsize=7.4,
            color="#555555", style="italic")
    ax.text(50, total_y - 1.2, f"{d['numero']}. {d['titulo']}", ha="center", va="center",
            fontsize=11.5, fontweight="bold", color="#1F4E79")
    fig.savefig(destino / f"{nombre}.png", dpi=300, bbox_inches="tight", facecolor="white")
    fig.savefig(destino / f"{nombre}.svg", bbox_inches="tight", facecolor="white")
    fig.savefig(destino / f"{nombre}.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------------------
# XLSX
# ---------------------------------------------------------------------------

def escribir_xlsx(ruta: Path, matrices: dict[str, list[list[str]]]) -> None:
    wb = Workbook()
    wb.remove(wb.active)
    for nombre, filas in matrices.items():
        ws = wb.create_sheet(title=nombre[:31])
        for r, fila in enumerate(filas, 1):
            for c, valor in enumerate(fila, 1):
                celda = ws.cell(row=r, column=c, value=str(valor))
                celda.alignment = Alignment(vertical="top", wrap_text=True)
                if r == 1:
                    celda.font = Font(bold=True, color="1F4E79", size=10)
                    celda.fill = PatternFill("solid", fgColor="DDEBF7")
                else:
                    celda.font = Font(size=9)
        for c in range(1, len(filas[0]) + 1):
            largo = max(len(str(f[c - 1])) for f in filas if c <= len(f))
            ws.column_dimensions[get_column_letter(c)].width = min(max(largo + 2, 12), 46)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(filas[0]))}{len(filas)}"
    wb.save(ruta)


# ---------------------------------------------------------------------------
# Empaquetado
# ---------------------------------------------------------------------------

def empaquetar(raiz: Path, zip_path: Path) -> Path:
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for archivo in sorted(raiz.rglob("*")):
            if archivo.is_file() and archivo.name != zip_path.name:
                z.write(archivo, archivo.relative_to(raiz.parent).as_posix())
    return zip_path
