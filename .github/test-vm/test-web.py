#!/usr/bin/env python3
"""A small web server for the Firefox checks of the VM test (check 20).

    test-web.py PORT

It listens on 127.0.0.1 only. Every page is an English article, except /fr,
the same article in French (the positive control of the translation check).
The page /cookie also sets a cookie that would last a day (goldfish_test=1),
so the test can see whether Firefox deletes cookies when it is closed.
"""
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

ARTICLE = """<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><title>The water cycle</title></head>
<body style="font-family: sans-serif; font-size: 20px; max-width: 50em; margin: 2em auto">
<h1>The water cycle</h1>
<p>The water cycle describes how water moves on, above and below the surface of the
Earth. Water evaporates from oceans, lakes and rivers when the sun warms it. The
water vapour rises, cools down and condenses into tiny droplets that form clouds.</p>
<p>When the droplets in a cloud grow large enough, they fall back to the ground as
rain, snow or hail. Some of this water flows over the land into rivers and back to
the sea. Some of it soaks into the ground and becomes groundwater, which plants take
up through their roots and which feeds springs and wells.</p>
<p>The cycle has no beginning and no end. The total amount of water on Earth stays
almost the same over time, but it changes its state between liquid, solid and gas
again and again.</p>
</body>
</html>
"""

FRENCH = """<!DOCTYPE html>
<html lang="fr">
<head><meta charset="utf-8"><title>Le cycle de l'eau</title></head>
<body style="font-family: sans-serif; font-size: 20px; max-width: 50em; margin: 2em auto">
<h1>Le cycle de l'eau</h1>
<p>Le cycle de l'eau décrit comment l'eau se déplace à la surface de la Terre, au-dessus
et en dessous. L'eau s'évapore des océans, des lacs et des rivières quand le soleil la
réchauffe. La vapeur d'eau monte, se refroidit et se condense en fines gouttelettes qui
forment les nuages.</p>
<p>Quand les gouttelettes d'un nuage deviennent assez grosses, elles retombent sur le sol
sous forme de pluie, de neige ou de grêle. Une partie de cette eau coule vers les rivières
et retourne à la mer. Une autre partie s'infiltre dans le sol et devient de l'eau
souterraine, que les plantes absorbent par leurs racines.</p>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        french = self.path.startswith("/fr")
        body = (FRENCH if french else ARTICLE).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Language", "fr" if french else "en")
        if self.path.startswith("/cookie"):
            self.send_header("Set-Cookie", "goldfish_test=1; Max-Age=86400; Path=/")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


HTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
