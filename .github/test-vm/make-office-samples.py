#!/usr/bin/env python3
"""Writes office files for the screenshots of Marmota Office (VM test,
check 21), which the website shows. The files are in office-samples/; run this
only to change them (python-pptx is no package of the test's Ubuntu).

    make-office-samples.py OUTDIR

  Wasserkreislauf.docx, Water-cycle.docx   a pupil's text with headings, a list
  Klassenfahrt.xlsx, Class-trip.xlsx       a table with sums and a chart
  Wasserkreislauf.pptx, Water-cycle.pptx   three slides with a diagram

German for the German pages, English for the English ones. The content is made up
and names no persons. Needs python-docx, openpyxl and python-pptx.
"""

import os
import re
import sys
import zipfile

from docx import Document
from docx.shared import Cm, Pt, RGBColor
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from pptx import Presentation
from pptx.dml.color import RGBColor as SlideColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Cm as SlideCm
from pptx.util import Pt as SlidePt

NAVY, BLUE, ORANGE, LIGHT = "1B2B4B", "2E75B6", "F5821F", "EAF2FA"


TEXTS = {
    "de": {
        "files": ("Wasserkreislauf.docx", "Klassenfahrt.xlsx", "Wasserkreislauf.pptx"),
        "lang": "de-DE",
        "title": "Der Wasserkreislauf",
        "intro": "Das Wasser auf der Erde geht nicht verloren. Es ist ständig unterwegs: vom Meer in die Luft, "
                 "von dort als Regen auf das Land und in Flüssen wieder zurück ins Meer. Diesen Weg nennt man "
                 "Wasserkreislauf.",
        "why": ("Was treibt den Kreislauf an?",
                "Die Sonne erwärmt das Wasser in Meeren, Seen und Flüssen. Ein Teil davon verdunstet und steigt "
                "als unsichtbarer Wasserdampf auf. In der Höhe ist es kälter. Dort wird der Dampf wieder zu "
                "kleinen Tropfen, und Wolken entstehen."),
        "steps": ("Die vier Schritte",
                  (("Verdunstung: ", "Wasser wird durch die Wärme der Sonne zu Wasserdampf."),
                   ("Kondensation: ", "Der Dampf kühlt ab und bildet Wolken."),
                   ("Niederschlag: ", "Es regnet, schneit oder hagelt."),
                   ("Abfluss: ", "Bäche, Flüsse und Grundwasser bringen das Wasser zurück."))),
        "end": ("Warum ist das wichtig?",
                "Pflanzen, Tiere und Menschen brauchen Süßwasser. Der Kreislauf liefert es immer wieder neu, "
                "denn beim Verdunsten bleibt das Salz im Meer zurück."),
        "sheet": "Kosten",
        "trip": "Klassenfahrt an die Ostsee",
        "head": ["Ausgabe", "pro Person", "Personen", "Summe"],
        "costs": ("Bahnfahrt", "Unterkunft", "Verpflegung", "Museum", "Schifffahrt"),
        "total": "Gesamt",
        "chart": "Kosten pro Person in Euro",
        "subject": "Sachunterricht",
        "arrows": ("Vier Schritte",
                   (("Verdunstung", "Die Sonne erwärmt das Wasser."), ("Wolken", "Der Dampf kühlt ab."),
                    ("Niederschlag", "Regen, Schnee oder Hagel fallen."),
                    ("Abfluss", "Flüsse führen das Wasser ins Meer."))),
        "points": ["Pflanzen, Tiere und Menschen brauchen Süßwasser.",
                   "Beim Verdunsten bleibt das Salz im Meer zurück.",
                   "Der Kreislauf liefert immer wieder neues Süßwasser."],
    },
    "en": {
        "files": ("Water-cycle.docx", "Class-trip.xlsx", "Water-cycle.pptx"),
        "lang": "en-GB",
        "title": "The water cycle",
        "intro": "The water on Earth never gets lost. It is always on the move: from the sea into the air, "
                 "from there to the land as rain, and back to the sea in rivers. This journey is called the "
                 "water cycle.",
        "why": ("What drives the cycle?",
                "The sun warms the water in seas, lakes and rivers. Some of it evaporates and rises as "
                "invisible water vapour. Higher up it is colder. There the vapour turns back into tiny "
                "drops, and clouds form."),
        "steps": ("The four steps",
                  (("Evaporation: ", "The warmth of the sun turns water into vapour."),
                   ("Condensation: ", "The vapour cools down and forms clouds."),
                   ("Precipitation: ", "It rains, snows or hails."),
                   ("Run-off: ", "Streams, rivers and groundwater carry the water back."))),
        "end": ("Why does it matter?",
                "Plants, animals and people need fresh water. The cycle keeps supplying it, because the "
                "salt stays behind in the sea when water evaporates."),
        "sheet": "Costs",
        "trip": "Class trip to the seaside",
        "head": ["Item", "per person", "People", "Total"],
        "costs": ("Train", "Hostel", "Meals", "Museum", "Boat trip"),
        "total": "Total",
        "chart": "Cost per person in euros",
        "subject": "Science",
        "arrows": ("Four steps",
                   (("Evaporation", "The sun warms the water."), ("Clouds", "The vapour cools down."),
                    ("Precipitation", "Rain, snow or hail falls."),
                    ("Run-off", "Rivers carry the water to the sea."))),
        "points": ["Plants, animals and people need fresh water.",
                   "The salt stays behind in the sea.",
                   "The cycle keeps supplying new fresh water."],
    },
}


def drop_thumbnail(path):
    """Removes the preview picture of python-docx's and python-pptx's empty
    template: Files would show a blank page instead of the file type's icon."""
    with zipfile.ZipFile(path) as source:
        parts = [(item, source.read(item)) for item in source.infolist()]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as target:
        for item, data in parts:
            if item.filename == "docProps/thumbnail.jpeg":
                continue
            if item.filename == "_rels/.rels":
                data = re.sub(rb"<Relationship [^>]*thumbnail[^>]*/>", b"", data)
            target.writestr(item, data)


def write_text(path, words):
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2.5)
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = "Aptos", Pt(12)
    normal.element.rPr.rFonts.set(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia", "Aptos")
    language = normal.element.rPr.makeelement(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}lang",
        {"{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val": words["lang"]})
    normal.element.rPr.append(language)

    def heading(text, size, color):
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.space_before = Pt(12)
        paragraph.paragraph_format.space_after = Pt(6)
        run = paragraph.add_run(text)
        run.font.name, run.font.size, run.bold = "Aptos Display", Pt(size), True
        run.font.color.rgb = RGBColor.from_string(color)

    heading(words["title"], 26, NAVY)
    document.add_paragraph(words["intro"])
    heading(words["why"][0], 16, BLUE)
    document.add_paragraph(words["why"][1])
    heading(words["steps"][0], 16, BLUE)
    for word, text in words["steps"][1]:
        paragraph = document.add_paragraph(style="List Bullet")
        paragraph.add_run(word).bold = True
        paragraph.add_run(text)
    heading(words["end"][0], 16, BLUE)
    document.add_paragraph(words["end"][1])
    document.save(path)
    drop_thumbnail(path)


def write_table(path, words):
    book = Workbook()
    sheet = book.active
    sheet.title = words["sheet"]
    sheet["A1"] = words["trip"]
    sheet["A1"].font = Font(name="Aptos Display", size=18, bold=True, color=NAVY)
    sheet.append([])
    sheet.append(words["head"])
    rows = list(zip(words["costs"], (38.5, 96, 54, 7.5, 14)))
    for number, (name, price) in enumerate(rows, start=4):
        sheet.append([name, price, 26, f"=B{number}*C{number}"])
    last = 3 + len(rows)
    sheet.append([words["total"], f"=SUM(B4:B{last})", None, f"=SUM(D4:D{last})"])
    for cell in sheet[3]:
        cell.font = Font(name="Aptos", size=12, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=BLUE)
        cell.alignment = Alignment(horizontal="left" if cell.column == 1 else "right")
    for row in sheet.iter_rows(min_row=4, max_row=last + 1, max_col=4):
        for cell in row:
            total = cell.row == last + 1
            cell.font = Font(name="Aptos", size=12, bold=total)
            if total:
                cell.fill = PatternFill("solid", fgColor=LIGHT)
            if cell.column in (2, 4):
                cell.number_format = '#,##0.00 "€"'
    for column, width in zip("ABCD", (22, 16, 14, 18)):
        sheet.column_dimensions[column].width = width
    chart = BarChart()
    chart.title, chart.legend, chart.style = words["chart"], None, 10
    chart.add_data(Reference(sheet, min_col=2, min_row=3, max_row=last), titles_from_data=True)
    chart.set_categories(Reference(sheet, min_col=1, min_row=4, max_row=last))
    chart.x_axis.delete = chart.y_axis.delete = False
    chart.width, chart.height = 17, 9
    sheet.add_chart(chart, "F3")
    book.save(path)


def write_slides(path, words):
    slides = Presentation()
    slides.slide_width, slides.slide_height = SlideCm(33.867), SlideCm(19.05)

    def text(slide, box, content, size, color, bold=False, align=PP_ALIGN.LEFT):
        frame = slide.shapes.add_textbox(*(SlideCm(v) for v in box)).text_frame
        frame.word_wrap = True
        for number, line in enumerate(content if isinstance(content, list) else [content]):
            paragraph = frame.paragraphs[0] if number == 0 else frame.add_paragraph()
            paragraph.alignment, paragraph.space_after = align, SlidePt(10)
            run = paragraph.add_run()
            run.text = line
            run._r.get_or_add_rPr().set("lang", words["lang"])
            run.font.name, run.font.size, run.font.bold = "Aptos", SlidePt(size), bold
            run.font.color.rgb = SlideColor.from_string(color)

    def shape(slide, kind, box, color, label=""):
        item = slide.shapes.add_shape(kind, *(SlideCm(v) for v in box))
        item.fill.solid()
        item.fill.fore_color.rgb = SlideColor.from_string(color)
        item.line.fill.background()
        if label:
            paragraph = item.text_frame.paragraphs[0]
            paragraph.alignment = PP_ALIGN.CENTER
            run = paragraph.add_run()
            run.text = label
            run._r.get_or_add_rPr().set("lang", words["lang"])
            run.font.name, run.font.size, run.font.bold = "Aptos", SlidePt(20), True
            run.font.color.rgb = SlideColor.from_string("FFFFFF")

    blank = slides.slide_layouts[6]
    first = slides.slides.add_slide(blank)
    shape(first, MSO_SHAPE.RECTANGLE, (0, 0, 33.867, 19.05), NAVY)
    shape(first, MSO_SHAPE.RECTANGLE, (2.5, 10.6, 6, 0.25), ORANGE)
    text(first, (2.2, 6.4, 29, 4), words["title"], 60, "FFFFFF", True)
    text(first, (2.2, 11.4, 29, 2), words["subject"], 28, "FFFFFF")
    second = slides.slides.add_slide(blank)
    text(second, (2.2, 1.2, 29, 3), words["arrows"][0], 44, NAVY, True)
    colors = (BLUE, "5B9BD5", NAVY, ORANGE)
    for number, ((label, line), color) in enumerate(zip(words["arrows"][1], colors)):
        left = 2.2 + number * 7.5
        shape(second, MSO_SHAPE.PENTAGON, (left, 6.2, 7.1, 3.2), color, label)
        text(second, (left, 10, 6.6, 4), line, 20, NAVY)
    third = slides.slides.add_slide(blank)
    text(third, (2.2, 1.2, 29, 3), words["end"][0], 44, NAVY, True)
    text(third, (2.2, 5.5, 29, 10), words["points"], 28, NAVY)
    slides.save(path)
    drop_thumbnail(path)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    folder = sys.argv[1]
    os.makedirs(folder, exist_ok=True)
    for words in TEXTS.values():
        for write, name in zip((write_text, write_table, write_slides), words["files"]):
            write(os.path.join(folder, name), words)


if __name__ == "__main__":
    main()
