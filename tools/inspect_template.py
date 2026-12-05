"""Inspecciona la plantilla DOCX: secciones, estilos y estructura de párrafos.

Uso:
    python tools/inspect_template.py <Plantilla.docx> [salida.json]

Sin el segundo argumento escribe en docs/referencias/plantilla_estructura.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "referencias" / "plantilla_estructura.json"

if len(sys.argv) < 2:
    print(__doc__)
    raise SystemExit(2)
PATH = Path(sys.argv[1])
if len(sys.argv) > 2:
    OUT = Path(sys.argv[2])

doc = Document(str(PATH))

sections = []
for section in doc.sections:
    sections.append(
        {
            "page_width_cm": round(section.page_width.cm, 2),
            "page_height_cm": round(section.page_height.cm, 2),
            "margins_cm": {
                "top": round(section.top_margin.cm, 2),
                "bottom": round(section.bottom_margin.cm, 2),
                "left": round(section.left_margin.cm, 2),
                "right": round(section.right_margin.cm, 2),
            },
            "header": [p.text for p in section.header.paragraphs if p.text.strip()],
            "footer": [p.text for p in section.footer.paragraphs if p.text.strip()],
        }
    )

paragraphs = []
for index, paragraph in enumerate(doc.paragraphs):
    runs = []
    for run in paragraph.runs:
        runs.append(
            {
                "text": run.text,
                "bold": run.bold,
                "italic": run.italic,
                "size_pt": run.font.size.pt if run.font.size else None,
                "font": run.font.name,
            }
        )
    paragraphs.append(
        {
            "index": index,
            "style": paragraph.style.name if paragraph.style else None,
            "text": paragraph.text,
            "alignment": str(paragraph.alignment) if paragraph.alignment is not None else None,
            "runs": runs,
        }
    )

style_names = sorted({p["style"] for p in paragraphs if p["style"]})
styles_info = {}
for name in style_names:
    try:
        style = doc.styles[name]
        styles_info[name] = {
            "type": str(style.type),
            "font": style.font.name,
            "size_pt": style.font.size.pt if style.font.size else None,
            "bold": style.font.bold,
            "color": str(style.font.color.rgb) if style.font.color and style.font.color.rgb else None,
        }
    except KeyError:
        styles_info[name] = None

payload = {
    "sections": sections,
    "paragraph_count": len(paragraphs),
    "table_count": len(doc.tables),
    "inline_shapes": len(doc.inline_shapes),
    "styles_used": styles_info,
    "paragraphs": paragraphs,
}

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

print("secciones:", len(sections))
for s in sections:
    print("  ", s["page_width_cm"], "x", s["page_height_cm"], "cm · márgenes", s["margins_cm"])
print("párrafos:", len(paragraphs), "| tablas:", len(doc.tables), "| imágenes:", len(doc.inline_shapes))
print("estilos usados:", style_names)
print("\n--- texto de la plantilla ---")
for p in paragraphs:
    if p["text"].strip():
        print(f"[{p['style']}] {p['text']}")
