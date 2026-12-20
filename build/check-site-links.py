#!/usr/bin/python3
"""Checks the links of the website in site/.

    python3 build/check-site-links.py

For every HTML page under site/ every relative href, src and srcset must name
a file in site/ (a folder means its index.html), and a #fragment must be an
id on the target page. Links to other sites, mailto: and the like are not
followed. Exits with 1 and lists the broken links if there are any.
"""

import html.parser
import os
import sys
import urllib.parse

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(REPO, "site")


class Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if value is None:
                continue
            if name == "id":
                self.ids.add(value)
            elif name in ("href", "src"):
                self.links.append(value)
            elif name in ("srcset", "data-srcset"):
                self.links.extend(part.split()[0] for part in value.split(",") if part.strip())


def parse(path, cache={}):
    if path not in cache:
        page = Page()
        with open(path, encoding="utf-8") as f:
            page.feed(f.read())
        cache[path] = page
    return cache[path]


def target(page_path, link):
    """The file a relative link points to, and its fragment."""
    parts = urllib.parse.urlsplit(link)
    if parts.scheme or parts.netloc or link.startswith("//"):
        return None, None
    path = urllib.parse.unquote(parts.path)
    if not path:
        return page_path, parts.fragment
    full = os.path.normpath(os.path.join(os.path.dirname(page_path), path))
    if path.endswith("/") or os.path.isdir(full):
        full = os.path.join(full, "index.html")
    return full, parts.fragment


def main():
    broken = []
    for folder, _, files in os.walk(SITE):
        for name in files:
            if not name.endswith(".html"):
                continue
            page_path = os.path.join(folder, name)
            for link in parse(page_path).links:
                full, fragment = target(page_path, link)
                if full is None:
                    continue
                where = os.path.relpath(page_path, SITE)
                if not full.startswith(SITE + os.sep) or not os.path.isfile(full):
                    broken.append(f"{where}: {link} (no such file)")
                elif fragment and full.endswith(".html") and fragment not in parse(full).ids:
                    broken.append(f"{where}: {link} (no id {fragment})")
    for line in sorted(set(broken)):
        print(line)
    if broken:
        print(f"{len(set(broken))} broken links", file=sys.stderr)
        return 1
    print("all links of site/ resolve")
    return 0


if __name__ == "__main__":
    sys.exit(main())
