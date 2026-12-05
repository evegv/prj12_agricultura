"""Extrae el texto y las tablas de un documento .docx a texto plano.

Uso:
    python tools/extract_docx.py <documento.docx> [salida.txt]

Sin el segundo argumento imprime el resultado por consola. Cada párrafo se
prefija con el nombre de su estilo para conservar la estructura del original.
"""
from __future__ import annotations

import sys
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph


def iter_block_items(parent):
    body = parent.element.body
    for child in body.iterchildren():
        if child.tag == qn("w:p"):
            yield Paragraph(child, parent)
        elif child.tag == qn("w:tbl"):
            yield Table(child, parent)


def extract(path: Path) -> str:
    doc = Document(str(path))
    lines: list[str] = []
    for block in iter_block_items(doc):
        if isinstance(block, Paragraph):
            text = block.text.strip()
            style = block.style.name if block.style is not None else ""
            if text:
                lines.append(f"[{style}] {text}")
        else:
            lines.append("[TABLE]")
            for row in block.rows:
                cells = [cell.text.strip().replace("\n", " / ") for cell in row.cells]
                lines.append("  | " + " | ".join(cells) + " |")
            lines.append("[/TABLE]")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    source = Path(argv[1])
    if not source.is_file():
        print(f"No existe el archivo: {source}")
        return 1
    text = extract(source)
    if len(argv) > 2:
        target = Path(argv[2])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        print(f"{len(text)} caracteres escritos en {target}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
