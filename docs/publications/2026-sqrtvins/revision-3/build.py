"""Build the EuRoC revision using the approved layout, formulas and original embedded figures."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

current = Path(__file__).resolve().parent
previous = current.parent / "revision-2"
spec = spec_from_file_location("sqrtvins_revision_two", previous / "build.py")
layout = module_from_spec(spec)
spec.loader.exec_module(layout)
original_figure = layout.figure
original_table = layout.Template.table

def figure(document, number, short_paper):
    layout.BASE = previous
    try:
        original_figure(document, number, short_paper)
    finally:
        layout.BASE = current

def table(document, rows):
    original_table(document, rows)
    if rows[0][0] != "Запись":
        return
    widths = (1470, 2680, 1974)
    last = document.body[-1]
    for column, width in zip(last.findall("w:tblGrid/w:gridCol", layout.NS), widths):
        column.set("{"+layout.W+"}w", str(width))
    for row in last.findall("w:tr", layout.NS):
        for cell_width, width in zip(row.findall("w:tc/w:tcPr/w:tcW", layout.NS), widths):
            cell_width.set("{"+layout.W+"}w", str(width))

layout.BASE = current
layout.figure = figure
layout.Template.table = table
for short_paper in (True, False):
    layout.main(short_paper)
