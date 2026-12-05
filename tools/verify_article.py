"""Verifica la estructura y el contenido del artículo generado."""
from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.shared import Emu

ROOT = Path(__file__).resolve().parent.parent

PATH = ROOT / "docs" / "articulo" / "SYMOS_articulo_investigacion.docx"
doc = Document(str(PATH))

paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
words = sum(len(text.split()) for text in paragraphs)

captions_tables = [t for t in paragraphs if re.match(r"^Tabla \d+\.", t)]
captions_figures = [t for t in paragraphs if re.match(r"^Figura \d+\.", t)]

print("párrafos con texto:", len(paragraphs))
print("palabras (sin tablas):", words)
print("tablas:", len(doc.tables), "| imágenes:", len(doc.inline_shapes))
print("leyendas de tabla:", len(captions_tables), "| leyendas de figura:", len(captions_figures))

print("\nTablas:")
for caption in captions_tables:
    print("  -", caption[:110])
print("\nFiguras:")
for caption in captions_figures:
    print("  -", caption[:110])

print("\nEncabezados:")
for paragraph in doc.paragraphs:
    if paragraph.style.name.startswith("Heading"):
        print(f"  [{paragraph.style.name}] {paragraph.text}")

# tamaño de las imágenes
print("\nImágenes (ancho en cm):")
for shape in doc.inline_shapes:
    print(f"  {shape.width.cm:.1f} x {shape.height.cm:.1f} cm")

# referencias cruzadas en el texto
body = " ".join(paragraphs)
for number in range(1, 10):
    t_refs = body.count(f"Tabla {number}")
    f_refs = body.count(f"Figura {number}")
    if t_refs or f_refs:
        print(f"  Tabla {number}: {t_refs} menciones · Figura {number}: {f_refs} menciones")

# comprobaciones mínimas
assert len(captions_tables) >= 6, "se requieren al menos 6 tablas"
assert len(captions_figures) >= 6, "se requieren al menos 6 figuras"
assert words > 4500, "el artículo es demasiado corto para una revista Q1"
print("\nVERIFICACIÓN ESTRUCTURAL: OK")
