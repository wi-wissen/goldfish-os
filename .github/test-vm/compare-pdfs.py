#!/usr/bin/env python3
"""Compares where the pages of PDF files begin (VM test, check 21).

    compare-pdfs.py same A.pdf B.pdf        exit 0 if the page breaks are equal
    compare-pdfs.py different A.pdf B.pdf   exit 0 if they differ
    compare-pdfs.py show A.pdf              print the pages

A page is described by its first three words (pdftotext from poppler-utils).
Two files have the same page breaks if they have the same number of pages
and every page starts with the same words. The PDFs come from the Word files
of make-test-docx.py, whose paragraphs start with a marker like CALIBRI7, so
the words also show in which part of the document a page begins.
"""

import subprocess
import sys


def pages(path):
    text = subprocess.run(["pdftotext", "-layout", path, "-"], check=True,
                          capture_output=True, text=True).stdout
    # pdftotext ends every page with a form feed.
    result = []
    for page in text.split("\f"):
        words = page.split()
        if words:
            result.append(" ".join(words[:3]))
    return result


def show(path, page_list):
    print(f"{path}: {len(page_list)} pages")
    for number, start in enumerate(page_list, 1):
        print(f"  page {number:2}: {start}")


def main(args):
    if len(args) == 2 and args[0] == "show":
        show(args[1], pages(args[1]))
        return 0
    if len(args) != 3 or args[0] not in ("same", "different"):
        print(__doc__, file=sys.stderr)
        return 2
    mode, first, second = args
    a, b = pages(first), pages(second)
    show(first, a)
    show(second, b)
    equal = a == b
    if equal:
        print("The page breaks are the same.")
    else:
        for number in range(max(len(a), len(b))):
            left = a[number] if number < len(a) else "(no page)"
            right = b[number] if number < len(b) else "(no page)"
            if left != right:
                print(f"First difference on page {number + 1}: '{left}' / '{right}'")
                break
    return 0 if equal == (mode == "same") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
