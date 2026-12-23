#!/usr/bin/env python3
"""Writes the Word documents for the page break check of the VM test.

    make-test-docx.py OUTDIR

The document has three parts, each starting on a new page and set in one
Microsoft font: Aptos, Calibri and Arial (11 pt, A4). Each part is long running
text that Marmota Office breaks into lines and pages by itself, so where a page
ends depends on the width and height of every character.

Three files are written, identical except for the font names:

  test.docx       Aptos, Calibri, Arial: the document under test.
  reference.docx  Intos, Carlito, Liberation Sans named directly: the layout
                  the metric-compatible replacement fonts give, without any
                  font replacement by Marmota Office.
  control.docx    DejaVu Sans for all three parts: a font with other widths.
                  Its layout must differ from the reference, which shows that
                  the comparison notices a wrong font.

The test opens the files in Marmota Office and compares the number of pages
and the first line of each page (marmota-probe.py): test.docx keeps its page breaks if
they are those of reference.docx. The text is generated from a fixed seed,
so the files are the same in every run. Needs python-docx.
"""

import os
import random
import sys

from docx import Document
from docx.enum.text import WD_BREAK
from docx.shared import Cm, Pt

WORDS = (
    "school computer forgets every restart the shared account starts fresh "
    "pupils teachers laptop desktop network printer document spreadsheet "
    "presentation video image music recording scanner calculator browser "
    "lesson homework project timetable classroom library science history "
    "geography mathematics language literature chemistry physics biology "
    "a an of to in on at by for with from into over under between through "
    "quickly slowly carefully together always never sometimes usually "
    "Wednesday September international communication responsibility "
    "understanding environment opportunity independent extraordinary"
).split()

PARTS = ("Aptos", "Calibri", "Arial")
VARIANTS = {
    "test.docx": {"Aptos": "Aptos", "Calibri": "Calibri", "Arial": "Arial"},
    "reference.docx": {"Aptos": "Intos", "Calibri": "Carlito", "Arial": "Liberation Sans"},
    "control.docx": {"Aptos": "DejaVu Sans", "Calibri": "DejaVu Sans", "Arial": "DejaVu Sans"},
}


def paragraphs(seed, count):
    """The same paragraphs for every variant: lists of words."""
    rng = random.Random(seed)
    return [[rng.choice(WORDS) for _ in range(rng.randint(90, 160))] for _ in range(count)]


def write(path, parts):
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2.5)
    section.top_margin = section.bottom_margin = Cm(2.5)
    first = True
    for name, font in parts:
        if not first:
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        first = False
        for number, words in enumerate(paragraphs(name, 14), 1):
            paragraph = doc.add_paragraph()
            run = paragraph.add_run(f"{name.upper()}{number} " + " ".join(words) + ".")
            run.font.name = font
            run.font.size = Pt(11)
    doc.save(path)


def main():
    outdir = sys.argv[1]
    os.makedirs(outdir, exist_ok=True)
    for filename, fonts in VARIANTS.items():
        write(os.path.join(outdir, filename), [(part, fonts[part]) for part in PARTS])


if __name__ == "__main__":
    main()
