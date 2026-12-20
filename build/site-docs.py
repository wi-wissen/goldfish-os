#!/usr/bin/python3
"""Writes the configuration part of the website documentation.

The pages site/config/ (overview), site/config/<file>/ (one per file of the
configuration package) and their German counterparts under site/de/config/
are generated from this script, so that the 18 pages share one layout and
one navigation. It also writes the documentation navigation into the
marked part of the pages written by hand, the install pages and the pages
of the classroom management (<!-- docs-nav --> ... <!-- /docs-nav -->).

The full example on each file's page is the file in installer/stick/examples/
(the source of truth). The messages under "Common mistakes" are the real
messages of the installer's checks (goldfish_config), computed here, so they
cannot drift from what a user sees.

    python3 build/site-docs.py           write the pages
    python3 build/site-docs.py --check   fail if a page is not up to date

It also writes the configuration editor with all files, installer/stick/config-editor.html,
from build/config-editor.html.in with the shared parts inlined
(site/assets/config-core.js, config-editor.js and config-editor.css, which the
file pages load as they are), so that the editor stays one file that works
without a network. It is not part of the website: the stick build copies it
to examples/config-editor.html. It has a Content-Security-Policy that allows
exactly its inline script and style.

The site itself stays plain HTML without a build step; run this script after
changing it or the editor's parts and commit the result.
build/check-config-docs.py runs --check.

The guides with pictures (the school server, site/server/ and site/de/server/)
are written from the files in build/site-guides/, one per page, see the
README there; their pictures in site/img/server/ are made from the VM tests'
screenshots by build/site-shots.py.

To add a group to the navigation (for example a later part of the
documentation), add it to NAV below.
"""

import base64
import glob
import hashlib
import html
import os
import re
import runpy
import struct
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = os.path.join(REPO, "installer/stick/examples")
sys.path.insert(0, os.path.join(REPO, "system/usr/lib/goldfish"))
import goldfish_config  # noqa: E402

TOPICS = ["device", "network", "admin", "apps", "desktop", "rooms", "netdrives", "classroom", "server"]
EDITOR_TEMPLATE = os.path.join(REPO, "build/config-editor.html.in")
# Pages written by hand (folder under site/ and site/de/, key in the
# navigation); this script only writes their navigation.
HANDWRITTEN = [("install", "install"), ("classroom", "teaching")]
EDITOR_PAGE = os.path.join(REPO, "installer/stick/config-editor.html")
# The guides with pictures: one file per page, each defines PAGE (see
# build/site-guides/README.md). Texts are pairs (German, English).
GUIDE_DIR = os.path.join(REPO, "build/site-guides")
GUIDES = sorted((runpy.run_path(f)["PAGE"] for f in glob.glob(os.path.join(GUIDE_DIR, "*.py"))),
                key=lambda g: g["order"])
GUIDE_IMAGES = "img/server/"


def guide_group(guide):
    """The group of the navigation a guide belongs to: "server" (the
    default) or "classroom" (its key "group")."""
    return guide.get("group", "server")


def guide_images(guide):
    """The folder of a guide's pictures under site/ (its key "images")."""
    return guide.get("images", GUIDE_IMAGES)

APP_LIST = os.path.join(REPO, "config/flatpaks.list")
SITE = "https://goldfish-os.wi7.net/"
REPO_URL = "https://github.com/wi-wissen/goldfish-os"
E = html.escape


def code(text):
    return "<code>" + E(text) + "</code>"


# --- Texts ---------------------------------------------------------------------------

UI = {
    "en": {
        "skip": "Skip to content", "home": "Goldfish OS home", "docs": "Documentation", "download": "Download",
        "language": "Language", "main_nav": "Main", "docs_nav": "Documentation",
        "group_install": "Installation", "group_config": "Configuration",
        "group_classroom": "In the classroom", "teaching": "Classroom management",
        "group_server": "School server", "zoom_group": "server",
        "install": "Step by step", "overview": "Overview",
        "purpose": "What it is for", "minimal": "The smallest useful file", "full": "Full example",
        "keys": "Every key", "mistakes": "Common mistakes", "message": "The message",
        "without": "Without the file:", "default": "Default:", "on_stick": "On the stick",
        "next": "Next:", "back": "All files",
        "editor_head": "Change it in the editor",
        "editor_intro": "Edit the example above in the form, or open your own file. The editor checks the file with the installer's rules while you type and downloads it when it is fine. Nothing leaves your browser.",
        "footer_licence": "Goldfish OS is open source under the GPL-3.0-or-later licence and built on Fedora Silverblue with GNOME.",
        "footer_photo": 'Wallpaper photo: Siegfried Poepperl, <a href="https://www.pexels.com/de-de/foto/lebendiger-eisvogel-thront-auf-einem-moosigen-ast-28400414/">Pexels</a> (<a href="https://www.pexels.com/license/">Pexels licence</a>).',
        "footer_privacy": "This website uses no cookies, no tracking and no external services.",
        "spec": "Specification", "other": "Deutsche Version",
        "readme_note": 'Technical details are in the <a href="' + REPO_URL + '#the-configuration-package">README on GitHub</a>.',
    },
    "de": {
        "skip": "Zum Inhalt springen", "home": "Goldfish OS – Startseite", "docs": "Dokumentation", "download": "Download",
        "language": "Sprache", "main_nav": "Hauptmenü", "docs_nav": "Dokumentation",
        "group_install": "Installation", "group_config": "Konfiguration",
        "group_classroom": "Im Unterricht", "teaching": "Klassenraum",
        "group_server": "Schulserver", "zoom_group": "server",
        "install": "Schritt für Schritt", "overview": "Überblick",
        "purpose": "Wofür", "minimal": "Die kleinste sinnvolle Datei", "full": "Vollständiges Beispiel",
        "keys": "Alle Schlüssel", "mistakes": "Häufige Fehler", "message": "Die Meldung",
        "without": "Ohne die Datei:", "default": "Voreinstellung:", "on_stick": "Auf dem Stick",
        "next": "Weiter:", "back": "Alle Dateien",
        "editor_head": "Im Editor ändern",
        "editor_intro": "Das Beispiel oben im Formular bearbeiten oder eine eigene Datei öffnen. Der Editor prüft die Datei schon beim Tippen mit den Regeln des Installers und lädt sie herunter, wenn sie in Ordnung ist. Nichts verlässt den Browser.",
        "footer_licence": "Goldfish OS ist Open Source unter der Lizenz GPL-3.0-or-later und basiert auf Fedora Silverblue mit GNOME.",
        "footer_photo": 'Foto des Hintergrundbilds: Siegfried Poepperl, <a href="https://www.pexels.com/de-de/foto/lebendiger-eisvogel-thront-auf-einem-moosigen-ast-28400414/">Pexels</a> (<a href="https://www.pexels.com/license/">Pexels-Lizenz</a>).',
        "footer_privacy": "Diese Website verwendet keine Cookies, kein Tracking und keine externen Dienste.",
        "spec": "Spezifikation (Englisch)", "other": "English version",
        "readme_note": 'Technische Einzelheiten stehen in der <a href="' + REPO_URL + '#the-configuration-package" hreflang="en">README auf GitHub</a> (Englisch).',
    },
}

# The documentation navigation: groups of (key, label key or text). A later
# part of the documentation is one more group here.
NAV = [
    ("group_install", [("install", None)]),
    ("group_config", [("overview", None)] + [(t, t + ".json") for t in TOPICS]),
    ("group_classroom", [("teaching", None)] + [(g["path"], None) for g in GUIDES if guide_group(g) == "classroom"]),
    ("group_server", [(g["path"], None) for g in GUIDES if guide_group(g) == "server"]),
]

# Per file: short title, purpose (HTML), without, the smallest useful file,
# the keys (key, type, description, default), extra sections, mistakes.
T = {}

T["device"] = {
    "en": {
        "title": "Room and number of one device",
        "lead": "Gives one device its name, so that the installer asks nothing about it.",
        "purpose": [
            "The device is named <code>&lt;room&gt;-&lt;number&gt;</code>, for example <code>r204-07</code>. With <code>device.json</code> on the stick the installer takes room and number from the file and asks nothing.",
            "<strong>Use it only on a stick for one single device.</strong> Every device installed from that stick gets the same name. For a whole room, leave the file out: the installer then asks for room and number on every device, and with <a href=\"../rooms/\"><code>rooms.json</code></a> it shows the school's rooms above the question.",
        ],
        "without": "The installer asks for room and number on every device.",
        "keys": [
            ("room", "text", "Letters a-z and digits; upper case becomes lower case.", "required"),
            ("number", "text", "Letters a-z and digits; room and number together at most 62 characters.", "required"),
            ("role", "text", "<code>\"teacher\"</code> makes the device the teacher PC of its room: there the app <em>Klassenraum</em> of the <a href=\"../../classroom/\">classroom management</a> opens without a password, and the device is not shown in it. <code>\"pupil\"</code> for every other device. Easier for a device that is already installed: the switch <em>Lehrerrechner</em> in Device setup.", "<code>\"pupil\"</code>"),
            ("server", "true/false", "<code>true</code> makes the device the <a href=\"../server/\">school server</a>, <code>false</code> keeps it from taking the role by the name in <code>server.json</code>. Easier: the switch <em>Schulserver</em> on the page <em>Server</em> of Device setup.", "the name in <code>server.json</code>"),
            ("cache", "true/false", "<code>true</code> gives the device the role cache (switch <em>Updates zwischenspeichern</em> in Device setup): it keeps the system image and the apps for the other devices, which use the cache of their own room first, then another, then the internet. Only the cache device then needs the <a href=\"https://github.com/wi-wissen/goldfish-os#school-web-filter\">hosts of the system and the apps</a> through a web filter; the other devices need none of them. <a href=\"../../server/cache/\">Cache updates, step by step</a>.", "<code>false</code>"),
            ("login", "text", "What the device shows at the start. <code>\"automatic\"</code> signs the shared account <em>Schule</em> in automatically. <code>\"screen\"</code> shows the login screen instead: a click on <em>Schule</em> signs in without a password, the admin account and accounts the school added ask for their password. Easier for a device that is already installed: <em>At the start</em> in Device setup.", "<code>\"automatic\"</code>"),
            ("updates", "text", "The update channel. <code>\"stable\"</code> gets a new version once the project releases it as stable. <code>\"testing\"</code> gets every new version that passed the automatic tests, a few days earlier. A version such as <code>\"2026.12.20.1\"</code> keeps the device on exactly that version. A device paired with a <a href=\"../server/\">school server</a> follows the channel set there instead. Easier: <em>Updates</em> on the page <em>Device</em> of Device setup.", "<code>\"stable\"</code>"),
        ],
    },
    "de": {
        "title": "Raum und Nummer eines Geräts",
        "lead": "Gibt einem Gerät seinen Namen, damit der Installer nicht danach fragt.",
        "purpose": [
            "Das Gerät heißt <code>&lt;Raum&gt;-&lt;Nummer&gt;</code>, zum Beispiel <code>r204-07</code>. Mit <code>device.json</code> auf dem Stick nimmt der Installer Raum und Nummer aus der Datei und fragt nicht.",
            "<strong>Nur auf einem Stick für ein einzelnes Gerät verwenden.</strong> Jedes Gerät, das von diesem Stick installiert wird, bekommt denselben Namen. Für einen ganzen Raum die Datei weglassen: Dann fragt der Installer auf jedem Gerät nach Raum und Nummer, und mit <a href=\"../rooms/\"><code>rooms.json</code></a> zeigt er die Räume der Schule über der Frage an.",
        ],
        "without": "Der Installer fragt auf jedem Gerät nach Raum und Nummer.",
        "keys": [
            ("room", "Text", "Buchstaben a-z und Ziffern; Großbuchstaben werden klein.", "Pflicht"),
            ("number", "Text", "Buchstaben a-z und Ziffern; Raum und Nummer zusammen höchstens 62 Zeichen.", "Pflicht"),
            ("role", "Text", "<code>\"teacher\"</code> macht das Gerät zum Lehrerrechner seines Raums: Dort öffnet sich die App <em>Klassenraum</em> der <a href=\"../../classroom/\">Klassenraum-Verwaltung</a> ohne Passwort, und das Gerät erscheint nicht darin. <code>\"pupil\"</code> für jedes andere Gerät. Einfacher bei einem schon installierten Gerät: der Schalter <em>Lehrerrechner</em> in der Geräte-Einrichtung.", "<code>\"pupil\"</code>"),
            ("server", "true/false", "<code>true</code> macht das Gerät zum <a href=\"../server/\">Schulserver</a>, <code>false</code> verhindert, dass es die Rolle über den Namen in <code>server.json</code> übernimmt. Einfacher: der Schalter <em>Schulserver</em> auf der Seite <em>Server</em> der Geräte-Einrichtung.", "der Name in <code>server.json</code>"),
            ("cache", "true/false", "<code>true</code> gibt dem Gerät die Rolle Zwischenspeicher (Schalter <em>Updates zwischenspeichern</em> in der Geräte-Einrichtung): Es hält System-Image und Apps für die anderen Geräte bereit; diese nehmen zuerst den Zwischenspeicher ihres Raums, dann einen anderen, dann das Internet. Nur das Gerät mit dem Zwischenspeicher braucht dann die <a href=\"https://github.com/wi-wissen/goldfish-os#school-web-filter\" hreflang=\"en\">Hosts des Systems und der Apps</a> durch einen Webfilter; die anderen Geräte brauchen keinen davon. <a href=\"../../server/cache/\">Updates zwischenspeichern, Schritt für Schritt</a>.", "<code>false</code>"),
            ("login", "Text", "Was das Gerät beim Start zeigt. <code>\"automatic\"</code> meldet das gemeinsame Konto <em>Schule</em> automatisch an. <code>\"screen\"</code> zeigt stattdessen den Anmeldebildschirm: Ein Klick auf <em>Schule</em> meldet ohne Passwort an, das Admin-Konto und von der Schule angelegte Konten fragen nach ihrem Passwort. Einfacher bei einem schon installierten Gerät: <em>Beim Start</em> in der Geräte-Einrichtung.", "<code>\"automatic\"</code>"),
            ("updates", "Text", "Der Update-Kanal. <code>\"stable\"</code> bekommt eine neue Version, sobald das Projekt sie als stabil freigibt. <code>\"testing\"</code> bekommt jede neue Version, die die automatischen Tests bestanden hat, einige Tage früher. Eine Version wie <code>\"2026.12.20.1\"</code> hält das Gerät genau auf dieser Version. Ein mit dem <a href=\"../server/\">Schulserver</a> verbundenes Gerät folgt stattdessen dem dort eingestellten Kanal. Einfacher: <em>Updates</em> auf der Seite <em>Gerät</em> der Geräte-Einrichtung.", "<code>\"stable\"</code>"),
        ],
    },
    "minimal": '{\n  "version": 1,\n  "room": "r204",\n  "number": "07"\n}\n',
    "mistakes": [
        ({"en": "A space or a dash in the room", "de": "Ein Leerzeichen oder Bindestrich im Raum"},
         '{\n  "version": 1,\n  "room": "Raum 204",\n  "number": "07"\n}\n'),
        ({"en": "The number without quotation marks", "de": "Die Nummer ohne Anführungszeichen"},
         '{\n  "version": 1,\n  "room": "r204",\n  "number": 7\n}\n'),
        ({"en": "A comma after the last entry", "de": "Ein Komma nach dem letzten Eintrag"},
         '{\n  "version": 1,\n  "room": "r204",\n  "number": "07",\n}\n'),
    ],
}

T["network"] = {
    "en": {
        "title": "Wi-Fi network and its password",
        "lead": "The Wi-Fi the devices join, with its password. Without it they use a network cable.",
        "purpose": [
            "The Wi-Fi network the devices join: WPA2 or WPA3 personal (one password for everyone), or an open network. Wi-Fi with a user name per person (802.1X, \"Enterprise\") is not supported.",
            "The Wi-Fi password is in this file, next to the network it belongs to. Without <code>password</code> the installer asks for it on every device. <strong>With the password the file holds a secret: keep the stick in a safe place.</strong> The device keeps its copy of the file without the password; the password is only in the Wi-Fi connection, which only the system can read. A device with a TPM 2.0 stores it encrypted, so a removed disk does not give it away.",
        ],
        "without": "Network cable only (the same without <code>wifi</code>).",
        "keys": [
            ("wifi.ssid", "text", "The network's name, at most 32 bytes.", "required in <code>wifi</code>"),
            ("wifi.password", "text", "8 to 63 characters, or <code>\"\"</code> for an open network.", "asked"),
            ("wifi.hidden", "<code>true</code> or <code>false</code>", "<code>true</code> if the network does not show its name.", "<code>false</code>"),
        ],
    },
    "de": {
        "title": "WLAN und sein Passwort",
        "lead": "Das WLAN, mit dem sich die Geräte verbinden, mit seinem Passwort. Ohne die Datei nutzen sie ein Netzwerkkabel.",
        "purpose": [
            "Das WLAN, mit dem sich die Geräte verbinden: WPA2 oder WPA3 Personal (ein Passwort für alle) oder ein offenes Netz. WLAN mit eigenem Benutzernamen pro Person (802.1X, „Enterprise“) wird nicht unterstützt.",
            "Das WLAN-Passwort steht in dieser Datei, beim Netz, zu dem es gehört. Ohne <code>password</code> fragt der Installer auf jedem Gerät danach. <strong>Mit dem Passwort enthält die Datei ein Geheimnis: den Stick sicher aufbewahren.</strong> Das Gerät behält seine Kopie der Datei ohne das Passwort; das Passwort steht nur in der WLAN-Verbindung, die nur das System lesen kann. Ein Gerät mit TPM 2.0 speichert es verschlüsselt, eine ausgebaute Festplatte verrät es also nicht.",
        ],
        "without": "Nur Netzwerkkabel (ebenso ohne <code>wifi</code>).",
        "keys": [
            ("wifi.ssid", "Text", "Der Name des Netzes, höchstens 32 Byte.", "Pflicht in <code>wifi</code>"),
            ("wifi.password", "Text", "8 bis 63 Zeichen, oder <code>\"\"</code> für ein offenes Netz.", "wird gefragt"),
            ("wifi.hidden", "<code>true</code> oder <code>false</code>", "<code>true</code>, wenn das Netz seinen Namen nicht anzeigt.", "<code>false</code>"),
        ],
    },
    "minimal": '{\n  "version": 1,\n  "wifi": { "ssid": "School Wi-Fi", "password": "our-wifi-password" }\n}\n',
    "mistakes": [
        ({"en": "A Wi-Fi password that is too short", "de": "Ein zu kurzes WLAN-Passwort"},
         '{\n  "version": 1,\n  "wifi": { "ssid": "School Wi-Fi", "password": "1234" }\n}\n'),
        ({"en": "\"yes\" instead of true", "de": "\"yes\" statt true"},
         '{\n  "version": 1,\n  "wifi": { "ssid": "School Wi-Fi", "hidden": "yes" }\n}\n'),
    ],
}

T["admin"] = {
    "en": {
        "title": "Admin password",
        "lead": "The password of the account admin, so that the installer does not ask for it on every device.",
        "purpose": [
            "<code>password</code> is the password of the account <code>admin</code> (the one that may change the device) and of the boot menu.",
            "It is never stored on the device as a file, never shown and never logged. It is only on this stick: <strong>keep the stick in a safe place</strong>, and delete the file when all devices are installed.",
        ],
        "without": "The installer asks for the admin password on every device.",
        "keys": [
            ("password", "text", "Password of the account <code>admin</code> and of the boot menu (user <code>root</code>); not the example value <code>change-me</code>.", "required"),
        ],
    },
    "de": {
        "title": "Admin-Passwort",
        "lead": "Das Passwort des Kontos admin, damit der Installer nicht auf jedem Gerät danach fragt.",
        "purpose": [
            "<code>password</code> ist das Passwort des Kontos <code>admin</code> (das das Gerät verändern darf) und des Bootmenüs.",
            "Es wird auf dem Gerät nie als Datei gespeichert, nie angezeigt und nie protokolliert. Es steht nur auf diesem Stick: <strong>den Stick sicher aufbewahren</strong> und die Datei löschen, wenn alle Geräte installiert sind.",
        ],
        "without": "Der Installer fragt auf jedem Gerät nach dem Admin-Passwort.",
        "keys": [
            ("password", "Text", "Passwort des Kontos <code>admin</code> und des Bootmenüs (Benutzer <code>root</code>); nicht der Beispielwert <code>change-me</code>.", "Pflicht"),
        ],
    },
    "minimal": '{\n  "version": 1,\n  "password": "Choose-a-good-one-42"\n}\n',
    "mistakes": [
        ({"en": "The example password left in", "de": "Das Beispielpasswort nicht geändert"},
         '{\n  "version": 1,\n  "password": "change-me"\n}\n'),
        ({"en": "The key of an older example", "de": "Der Schlüssel eines älteren Beispiels"},
         '{\n  "version": 1,\n  "admin_password": "Choose-a-good-one-42"\n}\n'),
    ],
}

T["apps"] = {
    "en": {
        "title": "Apps added, removed or replaced",
        "lead": "Which apps the devices install: more of them, fewer, or a list of your own.",
        "purpose": [
            "Every device installs the <a href=\"#default\">default list of apps</a> below at its first start. <code>apps.json</code> changes that list for the devices of this stick, in one of two ways:",
            "<strong>Keep the default and change it:</strong> <code>add</code> names apps to install as well, <code>remove</code> names apps of the default list to leave out. Everything else stays the default, also when a later version of Goldfish OS changes it.",
            "<strong>Write the whole list yourself:</strong> <code>apps</code> is the complete list, and the devices install exactly these apps. Copy the default list below as a start and change it.",
        ],
        "default_head": "The default list",
        "default_intro": "Without <code>apps.json</code> every device installs these apps. To leave one out, put its ID under <code>remove</code>, for example for Secrets: <code>\"remove\": [\"org.gnome.World.Secrets\"]</code>.",
        "default_copy": "The same list as a complete <code>apps.json</code> with <code>apps</code>, to copy and change:",
        "default_name": "App", "default_id": "ID",
        "sections": [
            ("Flatpak and Flathub", [
                "The apps come as <strong>Flatpaks</strong>: a way to install an app on Linux that works the same on every system and keeps the app apart from the rest of the system. Most Flatpaks come from <a href=\"https://flathub.org\"><strong>Flathub</strong></a>, the central app store for Linux, with more than 3,000 apps that are free to install, from school software to graphics, music and programming. Goldfish OS can install any app from Flathub; it does not limit it to a subset.",
            ]),
            ("Finding an app and its ID", [
                "Search for the app on <a href=\"https://flathub.org\">flathub.org</a> and open its page. Its <strong>app ID</strong> is the last part of the page's address: for the GNOME calculator the page is <code>flathub.org/apps/org.gnome.Calculator</code>, so the ID is <code>org.gnome.Calculator</code>. Copy the ID exactly, with upper and lower case.",
            ]),
            ("Apps from outside Flathub", [
                "Some apps are published elsewhere, with a <code>.flatpakref</code> file. Put its <code>https://</code> address in the list instead of an ID, for example <code>https://dl.flatpark.org/app.concat.editor.flatpakref</code> (Concat, preinstalled this way).",
            ]),
            ("Good to know", [
                "Apps that are no longer in the list are uninstalled. Before it erases anything, the installer checks that Flathub and every <code>.flatpakref</code> address can be reached. The apps are downloaded at the device's first start (about 2.5 GB for the default list), so switch many devices on in batches.",
            ]),
        ],
        "without": "The default list.",
        "keys": [
            ("add", "list of texts", "App IDs or <code>.flatpakref</code> addresses added to the default list.", "none"),
            ("remove", "list of texts", "Entries removed from the default list.", "none"),
            ("apps", "list of texts", "The whole list instead of the default; not together with <code>add</code> or <code>remove</code>.", "the default list"),
        ],
    },
    "de": {
        "title": "Apps hinzufügen, entfernen oder ersetzen",
        "lead": "Welche Apps die Geräte installieren: mehr, weniger oder eine eigene Liste.",
        "purpose": [
            "Jedes Gerät installiert beim ersten Start die <a href=\"#default\">Standardliste der Apps</a> weiter unten. <code>apps.json</code> ändert diese Liste für die Geräte dieses Sticks, auf eine von zwei Arten:",
            "<strong>Die Standardliste behalten und ändern:</strong> <code>add</code> nennt Apps, die zusätzlich installiert werden, <code>remove</code> nennt Apps der Standardliste, die wegfallen. Alles andere bleibt Standard, auch wenn eine spätere Version von Goldfish OS die Standardliste ändert.",
            "<strong>Die ganze Liste selbst schreiben:</strong> <code>apps</code> ist die vollständige Liste, und die Geräte installieren genau diese Apps. Dafür die Standardliste unten kopieren und anpassen.",
        ],
        "default_head": "Die Standardliste",
        "default_intro": "Ohne <code>apps.json</code> installiert jedes Gerät diese Apps. Um eine wegzulassen, ihre ID unter <code>remove</code> eintragen, zum Beispiel für Secrets: <code>\"remove\": [\"org.gnome.World.Secrets\"]</code>.",
        "default_copy": "Dieselbe Liste als vollständige <code>apps.json</code> mit <code>apps</code>, zum Kopieren und Anpassen:",
        "default_name": "App", "default_id": "ID",
        "sections": [
            ("Flatpak und Flathub", [
                "Die Apps kommen als <strong>Flatpaks</strong>: eine Art, unter Linux Apps zu installieren, die auf jedem System gleich funktioniert und die App vom übrigen System trennt. Die meisten Flatpaks kommen von <a href=\"https://flathub.org\"><strong>Flathub</strong></a>, dem zentralen App-Store für Linux, mit über 3.000 Apps, die kostenlos installiert werden können, von Schulsoftware über Grafik und Musik bis zum Programmieren. Goldfish OS kann jede App von Flathub installieren und beschränkt Flathub nicht auf eine Auswahl.",
            ]),
            ("Eine App und ihre ID finden", [
                "Die App auf <a href=\"https://flathub.org\">flathub.org</a> suchen und ihre Seite öffnen. Ihre <strong>App-ID</strong> ist der letzte Teil der Adresse der Seite: Beim GNOME-Taschenrechner heißt die Seite <code>flathub.org/apps/org.gnome.Calculator</code>, die ID ist also <code>org.gnome.Calculator</code>. Die ID genau abschreiben, mit Groß- und Kleinschreibung.",
            ]),
            ("Apps außerhalb von Flathub", [
                "Manche Apps werden anderswo veröffentlicht, mit einer <code>.flatpakref</code>-Datei. Dann statt einer ID deren <code>https://</code>-Adresse in die Liste schreiben, zum Beispiel <code>https://dl.flatpark.org/app.concat.editor.flatpakref</code> (Concat, so vorinstalliert).",
            ]),
            ("Gut zu wissen", [
                "Apps, die nicht mehr in der Liste stehen, werden deinstalliert. Bevor er etwas löscht, prüft der Installer, ob Flathub und jede <code>.flatpakref</code>-Adresse erreichbar sind. Die Apps werden beim ersten Start des Geräts heruntergeladen (etwa 2,5 GB für die Standardliste); viele Geräte daher in Gruppen einschalten.",
            ]),
        ],
        "without": "Die Standardliste.",
        "keys": [
            ("add", "Liste von Texten", "App-IDs oder <code>.flatpakref</code>-Adressen, die zur Standardliste kommen.", "keine"),
            ("remove", "Liste von Texten", "Einträge, die aus der Standardliste entfernt werden.", "keine"),
            ("apps", "Liste von Texten", "Die ganze Liste statt der Standardliste; nicht zusammen mit <code>add</code> oder <code>remove</code>.", "die Standardliste"),
        ],
    },
    "minimal": '{\n  "version": 1,\n  "add": ["org.gimp.GIMP"]\n}\n',
    "mistakes": [
        ({"en": "The app's name instead of its ID", "de": "Der Name der App statt ihrer ID"},
         '{\n  "version": 1,\n  "add": ["GIMP"]\n}\n'),
        ({"en": "The address of the Flathub page instead of the ID", "de": "Die Adresse der Flathub-Seite statt der ID"},
         '{\n  "version": 1,\n  "add": ["https://flathub.org/apps/org.gimp.GIMP"]\n}\n'),
        ({"en": "\"apps\" together with \"add\"", "de": "\"apps\" zusammen mit \"add\""},
         '{\n  "version": 1,\n  "apps": ["org.mozilla.firefox"],\n  "add": ["org.gimp.GIMP"]\n}\n'),
    ],
}

T["desktop"] = {
    "en": {
        "title": "Bookmarks, wallpaper, pointer speeds",
        "lead": "Firefox bookmarks, the desktop background and the speed of mouse and touchpad.",
        "purpose": [
            "The bookmarks appear in the Firefox toolbar of the shared account. The wallpaper is a JPEG or PNG picture that you copy next to <code>desktop.json</code> on the stick. The pointer speeds apply from the next login.",
        ],
        "without": "No bookmarks (the bookmarks toolbar stays hidden), the system's wallpaper, the pointer speeds of the school's <code>school.env</code>.",
        "keys": [
            ("bookmarks", "list of <code>{\"title\", \"url\"}</code>", "Bookmarks in the Firefox toolbar; <code>url</code> starts with <code>http://</code> or <code>https://</code>.", "none"),
            ("wallpaper", "text", "File name of a JPEG or PNG picture next to <code>desktop.json</code>, at most 20 MB.", "the system's wallpaper"),
            ("pointer.touchpad_speed", "number", "-1.0 (slow) to 1.0 (fast).", "<code>TOUCHPAD_SPEED</code> of <code>school.env</code>"),
            ("pointer.mouse_speed", "number", "-1.0 to 1.0.", "<code>MOUSE_SPEED</code> of <code>school.env</code>"),
        ],
    },
    "de": {
        "title": "Lesezeichen, Hintergrundbild, Zeigergeschwindigkeit",
        "lead": "Firefox-Lesezeichen, das Hintergrundbild und die Geschwindigkeit von Maus und Touchpad.",
        "purpose": [
            "Die Lesezeichen erscheinen in der Firefox-Leiste des gemeinsamen Kontos. Das Hintergrundbild ist ein JPEG- oder PNG-Bild, das neben <code>desktop.json</code> auf den Stick kopiert wird. Die Zeigergeschwindigkeiten gelten ab der nächsten Anmeldung.",
        ],
        "without": "Keine Lesezeichen (die Lesezeichenleiste bleibt verborgen), das Hintergrundbild des Systems, die Zeigergeschwindigkeiten aus der <code>school.env</code> der Schule.",
        "keys": [
            ("bookmarks", "Liste von <code>{\"title\", \"url\"}</code>", "Lesezeichen in der Firefox-Leiste; <code>url</code> beginnt mit <code>http://</code> oder <code>https://</code>.", "keine"),
            ("wallpaper", "Text", "Dateiname eines JPEG- oder PNG-Bildes neben <code>desktop.json</code>, höchstens 20 MB.", "Hintergrundbild des Systems"),
            ("pointer.touchpad_speed", "Zahl", "-1.0 (langsam) bis 1.0 (schnell).", "<code>TOUCHPAD_SPEED</code> aus <code>school.env</code>"),
            ("pointer.mouse_speed", "Zahl", "-1.0 bis 1.0.", "<code>MOUSE_SPEED</code> aus <code>school.env</code>"),
        ],
    },
    "minimal": '{\n  "version": 1,\n  "bookmarks": [\n    { "title": "LernSax", "url": "https://www.lernsax.de" }\n  ]\n}\n',
    "mistakes": [
        ({"en": "An address without https://", "de": "Eine Adresse ohne https://"},
         '{\n  "version": 1,\n  "bookmarks": [\n    { "title": "LernSax", "url": "www.lernsax.de" }\n  ]\n}\n'),
        ({"en": "A decimal comma", "de": "Ein Dezimalkomma"},
         '{\n  "version": 1,\n  "pointer": { "mouse_speed": 0,5 }\n}\n'),
        ({"en": "A speed outside -1.0 to 1.0", "de": "Eine Geschwindigkeit außerhalb von -1.0 bis 1.0"},
         '{\n  "version": 1,\n  "pointer": { "mouse_speed": 5 }\n}\n'),
    ],
}

T["rooms"] = {
    "en": {
        "title": "Rooms and their printers",
        "lead": "The school's rooms, shown in the installer, and the printers of each room.",
        "purpose": [
            "The installer shows the rooms of <code>rooms.json</code> above the room question; the room is still typed. A device in a room of the list gets that room's printers, the first one as its default printer. A device in any other room gets <code>default_printers</code>. A printer can belong to several rooms.",
            "<strong>As soon as the file lists printers, the devices no longer search the network for printers</strong>, also in a room without printers. Without printers in the file, every printer that announces itself in the network appears.",
        ],
        "sections": [
            ("The printer's address", [
                "Every printer must support driverless printing (IPP Everywhere, AirPrint or Mopria); nearly every network printer since about 2015 does.",
                "<strong>The printer has a fixed IP address:</strong> <code>ipp://192.168.10.25/ipp/print</code>.",
                "<strong>It has no fixed IP address:</strong> use its Bonjour name, the name the printer announces itself with in the network. It is on the printer's network status page (print it from the printer's menu). Add <code>.local</code>: the name <code>hp-lehrerzimmer</code> becomes <code>ipp://hp-lehrerzimmer.local/ipp/print</code>. Bonjour names only work when the printer and the devices are in the same network segment.",
                "In the <a href=\"#editor\">editor on this page</a> type only the IP address or the Bonjour name; it builds the address.",
            ]),
        ],
        "without": "The room is typed during the installation; printers are found in the network automatically.",
        "keys": [
            ("rooms[].name", "text", "The room as in the device name: letters a-z and digits; unique.", "required"),
            ("rooms[].printers", "list of printer names", "The room's printers; the first is the default printer. Each must be in <code>printers</code>.", "no printer"),
            ("printers[].name", "text", "Queue name: letters, digits, <code>-</code>, <code>_</code>, <code>.</code>, no spaces; unique.", "required"),
            ("printers[].uri", "text", "<code>ipp://</code> or <code>ipps://</code> address of the printer, with its IP address or its <code>.local</code> name.", "required"),
            ("printers[].description", "text", "Name shown in print dialogs.", "the queue name"),
            ("printers[].location", "text", "Location shown in print dialogs.", "empty"),
            ("default_printers", "list of printer names", "The printers of a device whose room is not in <code>rooms</code>.", "no printer"),
        ],
        "extra_keys": "Other keys in a room are ignored, so that later versions can add to a room.",
    },
    "de": {
        "title": "Räume und ihre Drucker",
        "lead": "Die Räume der Schule, im Installer angezeigt, und die Drucker jedes Raums.",
        "purpose": [
            "Der Installer zeigt die Räume aus <code>rooms.json</code> über der Frage nach dem Raum an; der Raum wird weiterhin eingetippt. Ein Gerät in einem Raum der Liste bekommt die Drucker dieses Raums, den ersten als Standarddrucker. Ein Gerät in jedem anderen Raum bekommt <code>default_printers</code>. Ein Drucker kann zu mehreren Räumen gehören.",
            "<strong>Sobald die Datei Drucker nennt, suchen die Geräte nicht mehr im Netz nach Druckern</strong>, auch in einem Raum ohne Drucker. Ohne Drucker in der Datei erscheint jeder Drucker, der sich im Netz meldet.",
        ],
        "sections": [
            ("Die Adresse des Druckers", [
                "Jeder Drucker muss treiberlos drucken können (IPP Everywhere, AirPrint oder Mopria); das kann fast jeder Netzwerkdrucker seit etwa 2015.",
                "<strong>Der Drucker hat eine feste IP-Adresse:</strong> <code>ipp://192.168.10.25/ipp/print</code>.",
                "<strong>Er hat keine feste IP-Adresse:</strong> seinen Bonjour-Namen verwenden, also den Namen, mit dem sich der Drucker im Netz meldet. Er steht auf der Netzwerk-Statusseite des Druckers (über das Menü des Druckers ausdrucken). Dahinter kommt <code>.local</code>: Aus dem Namen <code>hp-lehrerzimmer</code> wird <code>ipp://hp-lehrerzimmer.local/ipp/print</code>. Bonjour-Namen funktionieren nur, wenn Drucker und Geräte im selben Netzwerksegment sind.",
                "Im <a href=\"#editor\">Editor auf dieser Seite</a> nur die IP-Adresse oder den Bonjour-Namen eintippen; er setzt die Adresse zusammen.",
            ]),
        ],
        "without": "Der Raum wird bei der Installation eingetippt; Drucker werden im Netz automatisch gefunden.",
        "keys": [
            ("rooms[].name", "Text", "Der Raum wie im Gerätenamen: Buchstaben a-z und Ziffern; eindeutig.", "Pflicht"),
            ("rooms[].printers", "Liste von Druckernamen", "Die Drucker des Raums; der erste ist der Standarddrucker. Jeder muss in <code>printers</code> stehen.", "kein Drucker"),
            ("printers[].name", "Text", "Name der Warteschlange: Buchstaben, Ziffern, <code>-</code>, <code>_</code>, <code>.</code>, keine Leerzeichen; eindeutig.", "Pflicht"),
            ("printers[].uri", "Text", "<code>ipp://</code>- oder <code>ipps://</code>-Adresse des Druckers, mit seiner IP-Adresse oder seinem <code>.local</code>-Namen.", "Pflicht"),
            ("printers[].description", "Text", "Name in den Druckdialogen.", "der Name der Warteschlange"),
            ("printers[].location", "Text", "Standort in den Druckdialogen.", "leer"),
            ("default_printers", "Liste von Druckernamen", "Die Drucker eines Geräts, dessen Raum nicht in <code>rooms</code> steht.", "kein Drucker"),
        ],
        "extra_keys": "Weitere Schlüssel in einem Raum werden ignoriert, damit spätere Versionen einem Raum etwas hinzufügen können.",
    },
    "minimal": ('{\n  "version": 1,\n  "rooms": [\n    { "name": "r204", "printers": ["Room-204"] },\n    { "name": "r205", "printers": ["Room-204"] }\n  ],\n'
                '  "printers": [\n    { "name": "Room-204", "uri": "ipp://192.168.10.25/ipp/print" }\n  ]\n}\n'),
    "mistakes": [
        ({"en": "A room names a printer that is not in \"printers\"", "de": "Ein Raum nennt einen Drucker, der nicht in \"printers\" steht"},
         '{\n  "version": 1,\n  "rooms": [\n    { "name": "r204", "printers": ["Room-205"] }\n  ],\n  "printers": [\n    { "name": "Room-204", "uri": "ipp://192.168.10.25/ipp/print" }\n  ]\n}\n'),
        ({"en": "The address of the printer's web page instead of ipp://", "de": "Die Adresse der Webseite des Druckers statt ipp://"},
         '{\n  "version": 1,\n  "printers": [\n    { "name": "Room-204", "uri": "http://192.168.10.25" }\n  ]\n}\n'),
        ({"en": "A space in the printer's name", "de": "Ein Leerzeichen im Druckernamen"},
         '{\n  "version": 1,\n  "printers": [\n    { "name": "Room 204", "uri": "ipp://192.168.10.25/ipp/print" }\n  ]\n}\n'),
    ],
}

T["netdrives"] = {
    "en": {
        "title": "Network drives for \u201cMeine Dateien\u201d",
        "lead": "The drives of the school server or a school cloud, after a sign-in at the start of the session.",
        "purpose": [
            "With this file a small window <strong>Meine Dateien</strong> opens at the start of the session. A pupil or teacher types their user name and password and presses <em>Anmelden</em>: the drives appear in Files and in the file dialogs of the apps (LibreOffice saves to them directly) until they press <em>Abmelden</em> next to the clock or the device restarts. <em>Ohne Anmeldung weiter</em> closes the window. The password is never saved.",
            "The file lists services (a school server, a cloud) under <code>services</code>; each has a name and its drives.",
        ],
        "sections": [
            ("Typical cases", [
                "<strong>Windows school server (SMB).</strong> <code>smb://server.school.example/{user}$</code> for the home share of each user (<code>{user}</code> is replaced by the user name typed in), <code>smb://server.school.example/shared</code> for a share of all. Put the Windows domain in <code>domain</code>.",
                "<strong>The <code>$</code> at the end</strong> belongs to the share's name, as Windows file servers use it: a share whose name ends with <code>$</code> is hidden, it does not show when you browse the server but opens by its exact name. Home folders are often shared this way under the user's name. Then <code>smb://server.school.example/{user}$</code> becomes <code>smb://server.school.example/anna.muster$</code> when anna.muster signs in. If your server keeps all home folders in one hidden share instead, for example <code>home$</code>, the address is <code>smb://server.school.example/home$/{user}</code>.",
                "<strong>LernSax.</strong> <code>davs://www.lernsax.de/webdav.php</code>; the user name is the LernSax e-mail address. Deleting over WebDAV is off in LernSax by default and can be allowed in the settings of each file storage.",
                "<strong>Nextcloud.</strong> <code>davs://cloud.example.org/remote.php/dav/files/{user}/</code>. Accounts with two-factor authentication need an app password (Nextcloud: <em>Settings, Security, Devices &amp; sessions</em>).",
                "<code>davs://</code> is encrypted; <code>dav://</code> is not and belongs only inside the school network.",
            ]),
        ],
        "without": "No network drives; the window does not start.",
        "keys": [
            ("services[].name", "text", "The server's name in the window.", "required"),
            ("services[].domain", "text", "Windows domain for the sign-in (letters, digits, <code>.</code>, <code>-</code>).", "none"),
            ("services[].drives[].name", "text", "The drive's name.", "required"),
            ("services[].drives[].url", "text", "<code>smb://</code>, <code>dav://</code> or <code>davs://</code> address; <code>{user}</code> is replaced by the user name given at sign-in.", "required"),
        ],
    },
    "de": {
        "title": "Netzlaufwerke für \u201eMeine Dateien\u201c",
        "lead": "Die Laufwerke des Schulservers oder einer Schul-Cloud, nach einer Anmeldung zu Beginn der Sitzung.",
        "purpose": [
            "Mit dieser Datei öffnet sich zu Beginn der Sitzung ein kleines Fenster <strong>Meine Dateien</strong>. Schüler:innen und Lehrkräfte geben Benutzername und Passwort ein und drücken <em>Anmelden</em>: Die Laufwerke erscheinen in Dateien und in den Dateidialogen der Apps (LibreOffice speichert direkt darauf), bis sie neben der Uhr <em>Abmelden</em> drücken oder das Gerät neu startet. <em>Ohne Anmeldung weiter</em> schließt das Fenster. Das Passwort wird nie gespeichert.",
            "Die Datei nennt unter <code>services</code> die Dienste (ein Schulserver, eine Cloud); jeder hat einen Namen und seine Laufwerke.",
        ],
        "sections": [
            ("Typische Fälle", [
                "<strong>Windows-Schulserver (SMB).</strong> <code>smb://server.schule.example/{user}$</code> für das Home-Laufwerk jedes Benutzers (<code>{user}</code> wird durch den eingegebenen Benutzernamen ersetzt), <code>smb://server.schule.example/tausch</code> für eine Freigabe aller. Die Windows-Domäne gehört in <code>domain</code>.",
                "<strong>Das <code>$</code> am Ende</strong> gehört zum Namen der Freigabe, wie Windows-Dateiserver ihn verwenden: Eine Freigabe, deren Name auf <code>$</code> endet, ist versteckt; sie erscheint nicht, wenn man den Server durchsucht, öffnet sich aber über ihren genauen Namen. Home-Laufwerke werden oft so unter dem Benutzernamen freigegeben. Dann wird aus <code>smb://server.schule.example/{user}$</code> bei der Anmeldung von anna.muster <code>smb://server.schule.example/anna.muster$</code>. Liegen alle Home-Laufwerke stattdessen in einer versteckten Freigabe, zum Beispiel <code>home$</code>, lautet die Adresse <code>smb://server.schule.example/home$/{user}</code>.",
                "<strong>LernSax.</strong> <code>davs://www.lernsax.de/webdav.php</code>; der Benutzername ist die LernSax-E-Mail-Adresse. Löschen über WebDAV ist in LernSax zunächst aus und lässt sich in den Einstellungen jeder Dateiablage erlauben.",
                "<strong>Nextcloud.</strong> <code>davs://cloud.example.org/remote.php/dav/files/{user}/</code>. Konten mit Zwei-Faktor-Anmeldung brauchen ein App-Passwort (Nextcloud: <em>Einstellungen, Sicherheit, Geräte &amp; Sitzungen</em>).",
                "<code>davs://</code> ist verschlüsselt; <code>dav://</code> nicht und gehört nur ins Schulnetz.",
            ]),
        ],
        "without": "Keine Netzlaufwerke; das Fenster startet nicht.",
        "keys": [
            ("services[].name", "Text", "Name des Servers im Fenster.", "Pflicht"),
            ("services[].domain", "Text", "Windows-Domäne für die Anmeldung (Buchstaben, Ziffern, <code>.</code>, <code>-</code>).", "keine"),
            ("services[].drives[].name", "Text", "Name des Laufwerks.", "Pflicht"),
            ("services[].drives[].url", "Text", "<code>smb://</code>-, <code>dav://</code>- oder <code>davs://</code>-Adresse; <code>{user}</code> wird durch den Benutzernamen der Anmeldung ersetzt.", "Pflicht"),
        ],
    },
    "minimal": '{\n  "version": 1,\n  "services": [\n    {\n      "name": "LernSax",\n      "drives": [\n        { "name": "LernSax", "url": "davs://www.lernsax.de/webdav.php" }\n      ]\n    }\n  ]\n}\n',
    "mistakes": [
        ({"en": "A space in the address", "de": "Ein Leerzeichen in der Adresse"},
         '{\n  "version": 1,\n  "services": [\n    {\n      "name": "School server",\n      "drives": [\n        { "name": "Shared", "url": "smb://server.school.example/shared files" }\n      ]\n    }\n  ]\n}\n'),
        ({"en": "A user name in the address", "de": "Ein Benutzername in der Adresse"},
         '{\n  "version": 1,\n  "services": [\n    {\n      "name": "School cloud",\n      "drives": [\n        { "name": "Cloud", "url": "davs://anna@cloud.school.example/remote.php/dav/files/anna/" }\n      ]\n    }\n  ]\n}\n'),
        ({"en": "https:// instead of davs://", "de": "https:// statt davs://"},
         '{\n  "version": 1,\n  "services": [\n    {\n      "name": "LernSax",\n      "drives": [\n        { "name": "LernSax", "url": "https://www.lernsax.de/webdav.php" }\n      ]\n    }\n  ]\n}\n'),
    ],
}


T["classroom"] = {
    "en": {
        "title": "School key of the classroom management",
        "lead": "Switches the classroom management on: the app Klassenraum shows the screens of a room, locks and controls them, switches the devices on and off and blocks their internet, network drives, USB sticks and media devices.",
        "purpose": [
            "With the app <strong>Klassenraum</strong> a teacher sees the screens of the devices in the room, locks them, controls one of them, switches them on, off or restarts them, blocks their internet, network drives, USB sticks or media devices and sees the signs the pupils raise (<em>Melden</em>) (<a href=\"../../classroom/\">what it does and how to set it up</a>). <code>classroom.json</code> switches it on. It holds the <strong>school key</strong>: <strong>one key for the whole school</strong>, the same on every device.",
            "<strong>Make the key once</strong>, with <strong>Generate key</strong> in the <a href=\"#editor\">editor on this page</a>, and download <code>classroom.json</code>. Put the same file on every installer stick of the school and keep it nowhere else. Do not generate a new key for every stick: devices with different keys do not reach each other.",
            "<strong>The file holds a secret.</strong> Whoever has it can view, control, lock and switch off every device of the school and block its internet. Keep the stick in a safe place. On the device the key is readable by root only; the shared account <code>schule</code> cannot read it. A device with a TPM 2.0 stores it encrypted, so a removed disk does not give it away.",
        ],
        "sections": [
            ("Getting the key onto the devices", [
                "<strong>At installation:</strong> with <code>classroom.json</code> on the stick, every device installed from it has the key.",
                "<strong>Devices that are already installed:</strong> sign in as <code>admin</code>, open <strong>Device setup</strong>, plug in the stick and press <strong>Apply</strong> on its page <strong>USB stick</strong>. It applies only the files on the stick; everything else stays as it is, so a stick with only <code>classroom.json</code> is enough.",
                "<strong>Checking it:</strong> Device setup shows the key's fingerprint on its page <em>Device</em> (<em>School key</em>). It is the same fingerprint the editor shows under the key; on a device without the file it says <em>Not set up</em>.",
                "<strong>A new key</strong> (for example after a stick was lost): generate it, put it on the sticks and read it on every device. Until a device has read the new key, the app of a device with the new key does not reach it.",
            ]),
            ("The teacher PC and who may open the app", [
                "The <strong>teacher PC</strong> of a room is the device with the switch <strong>Lehrerrechner</strong> on the page <em>Device</em> of Device setup (then press <em>Apply</em>), or with <code>\"role\": \"teacher\"</code> in <a href=\"../device/\"><code>device.json</code></a> on a stick for that one device. On the teacher PC the app <em>Klassenraum</em> opens <strong>without a password</strong>, and the teacher PC itself does not appear among the devices.",
                "On <strong>every other device</strong> with the school key the app asks for the <strong>admin password</strong>, every time; nothing is remembered. Devices without <code>classroom.json</code> have no app <em>Klassenraum</em>, are not announced in the network and cannot be reached.",
            ]),
            ("With a school server", [
                "A <a href=\"../server/\">school server</a> changes nothing of the above: every device keeps the school key, and the teacher PC and the admin password work as before, also while the server is off. Put <code>classroom.json</code> on the school server too (on its stick, or the page <em>USB stick</em> of its <em>Device setup</em>).",
                "In addition, a <strong>Lehrer:in</strong> who signs in with <em>Meine Dateien</em> on any device of the school gets the permission for <em>Klassenraum</em> on that device without the admin password, until signing out, at the latest until midnight. Schüler:innen get no permission.",
                "On the school server, the page <em>Geräte</em> of the app <em>Schulserver</em> switches devices on, restarts them, switches them off and loads updates (<em>Update jetzt laden</em>); a restart or switch-off is announced on the device 60 seconds before. Teacher PCs too, but only these commands.",
            ]),
        ],
        "without": "No classroom management: no app Klassenraum, the device is not announced in the network, cannot be viewed, controlled, locked or switched, and shows no indicator.",
        "keys": [
            ("private_key", "text", "The school key: an Ed25519 private key in OpenSSH's format without a passphrase, the text from <code>-----BEGIN OPENSSH PRIVATE KEY-----</code> to <code>-----END OPENSSH PRIVATE KEY-----</code> with <code>\\n</code> for the line ends. <strong>Generate key</strong> in the editor writes it; not the example value <code>generate-me</code>.", "required"),
        ],
    },
    "de": {
        "title": "Schulschlüssel der Klassenraum-Verwaltung",
        "lead": "Schaltet die Klassenraum-Verwaltung ein: Die App Klassenraum zeigt die Bildschirme eines Raums, sperrt und steuert sie, schaltet die Geräte ein und aus und sperrt Internet, Netzlaufwerke, USB-Sticks und Mediengeräte.",
        "purpose": [
            "Mit der App <strong>Klassenraum</strong> sehen Lehrer:innen die Bildschirme der Geräte im Raum, sperren sie, steuern eines davon, schalten sie ein, aus oder starten sie neu, sperren Internet, Netzlaufwerke, USB-Sticks oder Mediengeräte und sehen die Zeichen, mit denen sich die Klasse meldet (<em>Melden</em>) (<a href=\"../../classroom/\">was sie kann und wie man sie einrichtet</a>). <code>classroom.json</code> schaltet sie ein. Die Datei enthält den <strong>Schulschlüssel</strong>: <strong>einen Schlüssel für die ganze Schule</strong>, auf jedem Gerät derselbe.",
            "<strong>Den Schlüssel einmal erzeugen</strong>, mit <strong>Schlüssel erzeugen</strong> im <a href=\"#editor\">Editor auf dieser Seite</a>, und <code>classroom.json</code> herunterladen. Dieselbe Datei auf jeden Installations-Stick der Schule legen und sonst nirgends aufbewahren. Nicht für jeden Stick einen neuen Schlüssel erzeugen: Geräte mit verschiedenen Schlüsseln erreichen einander nicht.",
            "<strong>Die Datei enthält ein Geheimnis.</strong> Wer sie hat, kann jedes Gerät der Schule ansehen, steuern, sperren und ausschalten und sein Internet sperren. Den Stick sicher aufbewahren. Auf dem Gerät kann nur root den Schlüssel lesen; das gemeinsame Konto <code>schule</code> nicht. Ein Gerät mit TPM 2.0 speichert ihn verschlüsselt, eine ausgebaute Festplatte verrät ihn also nicht.",
        ],
        "sections": [
            ("Den Schlüssel auf die Geräte bringen", [
                "<strong>Bei der Installation:</strong> Liegt <code>classroom.json</code> auf dem Stick, hat jedes davon installierte Gerät den Schlüssel.",
                "<strong>Bereits installierte Geräte:</strong> als <code>admin</code> anmelden, <strong>Geräte-Einrichtung</strong> öffnen, den Stick einstecken und auf der Seite <strong>USB-Stick</strong> <strong>Übernehmen</strong> drücken. Übernommen werden nur die Dateien auf dem Stick; alles andere bleibt, wie es ist. Ein Stick mit nur <code>classroom.json</code> genügt also.",
                "<strong>Prüfen:</strong> Die Geräte-Einrichtung zeigt auf ihrer Seite <em>Gerät</em> den Fingerabdruck des Schlüssels (<em>Schulschlüssel</em>). Es ist derselbe Fingerabdruck, den der Editor unter dem Schlüssel zeigt; auf einem Gerät ohne die Datei steht dort <em>Nicht eingerichtet</em>.",
                "<strong>Ein neuer Schlüssel</strong> (etwa nach einem verlorenen Stick): erzeugen, auf die Sticks legen und auf jedem Gerät einlesen. Bis ein Gerät den neuen Schlüssel eingelesen hat, erreicht es die App eines Geräts mit dem neuen Schlüssel nicht.",
            ]),
            ("Der Lehrerrechner und wer die App öffnen darf", [
                "Der <strong>Lehrerrechner</strong> eines Raums ist das Gerät mit dem Schalter <strong>Lehrerrechner</strong> auf der Seite <em>Gerät</em> der Geräte-Einrichtung (danach <em>Übernehmen</em> drücken), oder mit <code>\"role\": \"teacher\"</code> in <a href=\"../device/\"><code>device.json</code></a> auf einem Stick für dieses eine Gerät. Auf dem Lehrerrechner öffnet sich die App <em>Klassenraum</em> <strong>ohne Passwort</strong>, und der Lehrerrechner selbst erscheint nicht unter den Geräten.",
                "Auf <strong>jedem anderen Gerät</strong> mit dem Schulschlüssel fragt die App nach dem <strong>Admin-Passwort</strong>, jedes Mal; nichts wird gemerkt. Geräte ohne <code>classroom.json</code> haben keine App <em>Klassenraum</em>, melden sich nicht im Netz an und sind nicht erreichbar.",
            ]),
            ("Mit einem Schulserver", [
                "Ein <a href=\"../server/\">Schulserver</a> ändert daran nichts: Jedes Gerät behält den Schulschlüssel, und Lehrerrechner und Admin-Passwort funktionieren wie bisher, auch wenn der Server aus ist. <code>classroom.json</code> gehört auch auf den Schulserver (auf seinen Stick, oder über die Seite <em>USB-Stick</em> seiner <em>Geräte-Einrichtung</em>).",
                "Zusätzlich bekommt eine <strong>Lehrer:in</strong>, die sich auf einem Gerät der Schule mit <em>Meine Dateien</em> anmeldet, auf diesem Gerät die Berechtigung für <em>Klassenraum</em> ohne Admin-Passwort, bis zur Abmeldung, spätestens bis Mitternacht. Schüler:innen bekommen keine Berechtigung.",
                "Auf dem Schulserver schaltet die Seite <em>Geräte</em> der App <em>Schulserver</em> Geräte ein, startet sie neu, schaltet sie aus und lädt Updates (<em>Update jetzt laden</em>); ein Neustart oder Ausschalten wird auf dem Gerät 60 Sekunden vorher angekündigt. Auch Lehrerrechner, aber nur diese Befehle.",
            ]),
        ],
        "without": "Keine Klassenraum-Verwaltung: keine App Klassenraum, das Gerät meldet sich nicht im Netz an, lässt sich weder ansehen, steuern, sperren noch schalten und zeigt keine Anzeige.",
        "keys": [
            ("private_key", "Text", "Der Schulschlüssel: ein privater Ed25519-Schlüssel im Format von OpenSSH ohne Passphrase, der Text von <code>-----BEGIN OPENSSH PRIVATE KEY-----</code> bis <code>-----END OPENSSH PRIVATE KEY-----</code> mit <code>\\n</code> für die Zeilenenden. <strong>Schlüssel erzeugen</strong> im Editor schreibt ihn; nicht der Beispielwert <code>generate-me</code>.", "Pflicht"),
        ],
    },
    # The placeholder: a real key is never shown. build/check-config-docs.py
    # checks this file with a key made for the check in its place.
    "minimal": '{\n  "version": 1,\n  "private_key": "generate-me"\n}\n',
    "mistakes": [
        ({"en": "The example value instead of a key", "de": "Der Beispielwert statt eines Schlüssels"},
         '{\n  "version": 1,\n  "private_key": "generate-me"\n}\n'),
        ({"en": "The public key instead of the private key", "de": "Der öffentliche statt des privaten Schlüssels"},
         '{\n  "version": 1,\n  "private_key": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIExample goldfish-classroom"\n}\n'),
        ({"en": "The key copied without its line ends", "de": "Der Schlüssel ohne seine Zeilenenden kopiert"},
         '{\n  "version": 1,\n  "private_key": "-----BEGIN OPENSSH PRIVATE KEY----- b3BlbnNzaC1rZXktdjE -----END OPENSSH PRIVATE KEY-----"\n}\n'),
    ],
}


T["server"] = {
    "en": {
        "title": "Pairing key of the school server",
        "lead": "Lets the devices of the school find the school server and pair with it by themselves, and names the device that is the school server.",
        "purpose": [
            "The <strong>school server</strong> is a Goldfish device with the role <em>Schulserver</em>. The devices of the school report to it, and its app <strong>Schulserver</strong> lists them (page <em>Geräte</em>, with export as CSV). <code>server.json</code> holds the <strong>pairing key</strong>: <strong>one key for the whole school</strong>, the same on every stick. With pictures, step by step: <a href=\"../../server/connect/\">Set up the school server and connect devices</a>.",
            "<strong>Make the key once</strong>, with <strong>Generate key</strong> in the <a href=\"#editor\">editor on this page</a>, or with <code>openssl rand -base64 32</code>, and put the same file on every installer stick of the school.",
            "<strong>The file holds a secret.</strong> Whoever has it can pair a device with the school server or pose as it. Keep the stick in a safe place. On the device the key is readable by root only, and a device with a TPM 2.0 stores it encrypted, so a removed disk does not give it away. The server never hands the file out.",
        ],
        "sections": [
            ("How the devices pair", [
                "The device named in <code>server</code> takes the role <em>Schulserver</em> by itself, at its first start and after <strong>Apply</strong> on the page <strong>USB stick</strong> of <strong>Device setup</strong>. Every other device with the key looks for the school server in the network and pairs with it: both sides prove that they have the key, without sending it. If the server is not there yet, the device tries again at every start and every update check.",
                "Without <code>server</code> the school server is the device on which the switch <em>Schulserver</em> is turned on in Device setup, and the other devices pair with the one school server in the network that has the key. If two have it, a device pairs with neither and Device setup says so.",
                "<strong>Without <code>server.json</code>:</strong> sign in as <code>admin</code>, open <strong>Device setup</strong>, page <em>Server</em>, press <strong>Connect</strong> next to the server and enter the server's admin password. The dialog shows a code; the same code is on the page <em>Server</em> of Device setup on the server.",
                "The switch <em>Schulserver</em> on the page <em>Server</em> of Device setup overrides <code>server</code> for that one device.",
            ]),
        ],
        "without": "No pairing by key: a device pairs only by hand in Device setup, with the server's admin password, and no device takes the role of the school server by itself.",
        "keys": [
            ("key", "text", "The pairing key: 32 random bytes in base64, 44 characters ending in <code>=</code>. <strong>Generate key</strong> in the editor writes it; not the example value <code>generate-me</code>.", "required"),
            ("server", "text", "The device name of the school server, room and number with a hyphen, for example <code>r12-01</code>. That device takes the role by itself.", "none"),
        ],
    },
    "de": {
        "title": "Verbindungsschlüssel des Schulservers",
        "lead": "Lässt die Geräte der Schule den Schulserver finden und sich von selbst mit ihm verbinden, und nennt das Gerät, das der Schulserver ist.",
        "purpose": [
            "Der <strong>Schulserver</strong> ist ein Goldfish-Gerät mit der Rolle <em>Schulserver</em>. Die Geräte der Schule melden sich bei ihm, und seine App <strong>Schulserver</strong> listet sie auf (Seite <em>Geräte</em>, mit Export als CSV). <code>server.json</code> enthält den <strong>Verbindungsschlüssel</strong>: <strong>einen Schlüssel für die ganze Schule</strong>, auf jedem Stick derselbe. Mit Bildern, Schritt für Schritt: <a href=\"../../server/connect/\">Schulserver einrichten und Geräte verbinden</a>.",
            "<strong>Den Schlüssel einmal erzeugen</strong>, mit <strong>Schlüssel erzeugen</strong> im <a href=\"#editor\">Editor auf dieser Seite</a> oder mit <code>openssl rand -base64 32</code>, und dieselbe Datei auf jeden Installations-Stick der Schule legen.",
            "<strong>Die Datei enthält ein Geheimnis.</strong> Wer sie hat, kann ein Gerät mit dem Schulserver verbinden oder sich als Schulserver ausgeben. Den Stick sicher aufbewahren. Auf dem Gerät kann nur root den Schlüssel lesen, und ein Gerät mit TPM 2.0 speichert ihn verschlüsselt, eine ausgebaute Festplatte verrät ihn also nicht. Der Server gibt die Datei nie weiter.",
        ],
        "sections": [
            ("Wie sich die Geräte verbinden", [
                "Das in <code>server</code> genannte Gerät übernimmt die Rolle <em>Schulserver</em> von selbst, beim ersten Start und nach <strong>Übernehmen</strong> auf der Seite <strong>USB-Stick</strong> der <strong>Geräte-Einrichtung</strong>. Jedes andere Gerät mit dem Schlüssel sucht den Schulserver im Netzwerk und verbindet sich mit ihm: Beide Seiten weisen nach, dass sie den Schlüssel haben, ohne ihn zu senden. Ist der Server noch nicht da, versucht es das Gerät bei jedem Start und jeder Update-Prüfung erneut.",
                "Ohne <code>server</code> ist der Schulserver das Gerät, auf dem in der Geräte-Einrichtung der Schalter <em>Schulserver</em> eingeschaltet ist, und die anderen Geräte verbinden sich mit dem einen Schulserver im Netzwerk, der den Schlüssel hat. Haben ihn zwei, verbindet sich ein Gerät mit keinem, und die Geräte-Einrichtung sagt das.",
                "<strong>Ohne <code>server.json</code>:</strong> als <code>admin</code> anmelden, <strong>Geräte-Einrichtung</strong> öffnen, Seite <em>Server</em>, neben dem Server <strong>Verbinden</strong> drücken und das Admin-Passwort des Servers eingeben. Der Dialog zeigt einen Code; derselbe Code steht auf der Seite <em>Server</em> der Geräte-Einrichtung des Servers.",
                "Der Schalter <em>Schulserver</em> auf der Seite <em>Server</em> der Geräte-Einrichtung geht für dieses eine Gerät vor <code>server</code>.",
            ]),
        ],
        "without": "Kein Verbinden per Schlüssel: Ein Gerät verbindet sich nur von Hand in der Geräte-Einrichtung, mit dem Admin-Passwort des Servers, und kein Gerät übernimmt die Rolle des Schulservers von selbst.",
        "keys": [
            ("key", "Text", "Der Verbindungsschlüssel: 32 Zufallsbytes in Base64, 44 Zeichen mit <code>=</code> am Ende. <strong>Schlüssel erzeugen</strong> im Editor schreibt ihn; nicht der Beispielwert <code>generate-me</code>.", "Pflicht"),
            ("server", "Text", "Der Gerätename des Schulservers, Raum und Nummer mit Bindestrich, zum Beispiel <code>r12-01</code>. Dieses Gerät übernimmt die Rolle von selbst.", "keiner"),
        ],
    },
    # The placeholder: a real key is never shown. build/check-config-docs.py
    # checks this file with a key made for the check in its place.
    "minimal": '{\n  "version": 1,\n  "key": "generate-me"\n}\n',
    "mistakes": [
        ({"en": "The example value instead of a key", "de": "Der Beispielwert statt eines Schlüssels"},
         '{\n  "version": 1,\n  "key": "generate-me"\n}\n'),
        ({"en": "A password instead of a generated key", "de": "Ein Passwort statt eines erzeugten Schlüssels"},
         '{\n  "version": 1,\n  "key": "OurSchool2026"\n}\n'),
        ({"en": "Only the room as the server's name", "de": "Nur der Raum als Name des Servers"},
         '{\n  "version": 1,\n  "key": "q3J0Xo8m2v1cW9yZbT5nLr6uE4aK7sPdH0fGjMiNlOw=",\n  "server": "r12"\n}\n'),
    ],
}


# The names of the apps of config/flatpaks.list, for the default list on the
# page of apps.json (Flathub's names, English and German). The page is built
# from config/flatpaks.list; an entry without a name here stops this script.
APP_NAMES = {
    "org.mozilla.firefox": ("Firefox", "Firefox"),
    "org.libreoffice.LibreOffice": ("LibreOffice", "LibreOffice"),
    "org.gnome.Papers": ("Document Viewer (Papers)", "Dokumentenbetrachter (Papers)"),
    "com.github.jeromerobert.pdfarranger": ("PDF Arranger", "PDF Arranger"),
    "org.gnome.TextEditor": ("Text Editor", "Texteditor"),
    "org.gnome.Calculator": ("Calculator", "Taschenrechner"),
    "org.gnome.Loupe": ("Image Viewer (Loupe)", "Bildbetrachter (Loupe)"),
    "org.gnome.Showtime": ("Video Player (Showtime)", "Videowiedergabe (Showtime)"),
    "https://dl.flatpark.org/app.concat.editor.flatpakref": ("Concat", "Concat"),
    "org.gnome.SoundRecorder": ("Sound Recorder", "Tonaufzeichner"),
    "org.nickvision.tubeconverter": ("Parabolic", "Parabolic"),
    "org.gnome.SimpleScan": ("Document Scanner", "Dokument-Scanner"),
    "org.gnome.World.Secrets": ("Secrets", "Secrets"),
    "net.nokyan.Resources": ("Resources", "Ressourcen"),
    "io.gitlab.adhami3310.Impression": ("Impression", "Impression"),
    "org.localsend.localsend_app": ("LocalSend", "LocalSend"),
    "org.gnome.NetworkDisplays": ("Network Displays", "Netzwerkbildschirme"),
    "org.gnome.Connections": ("Connections", "Verbindungen"),
    "org.gtk.Gtk3theme.adw-gtk3": ("adw-gtk3 (look of older apps, not an app)", "adw-gtk3 (Aussehen älterer Apps, keine App)"),
}

# The page of an app that does not come from Flathub (a .flatpakref URL of
# config/flatpaks.list). Flathub apps link to https://flathub.org/apps/<ID>;
# a .flatpakref without a page here is shown without a link.
APP_PAGES = {
    "https://dl.flatpark.org/app.concat.editor.flatpakref": "https://flatpark.org/apps/app.concat.editor/",
}


def app_page(entry):
    """The web page of an entry of the app list, or None."""
    if "://" in entry:
        return APP_PAGES.get(entry)
    return "https://flathub.org/apps/" + entry


def default_apps():
    """The entries of config/flatpaks.list, as goldfish-apps reads them."""
    entries = []
    with open(APP_LIST, encoding="utf-8") as f:
        for line in f:
            entry = line.split("#", 1)[0].strip()
            if entry:
                entries.append(entry)
    return entries


def default_apps_json():
    """The default list as a complete apps.json with "apps", in the layout of
    the example files (and of the editor's files)."""
    return '{\n  "version": 1,\n  "apps": [\n' + ",\n".join('    "' + e + '"' for e in default_apps()) + "\n  ]\n}\n"


def default_section(lang):
    t = T["apps"][lang]
    rows = []
    for entry in default_apps():
        if entry not in APP_NAMES:
            raise SystemExit(f"site-docs: {entry} of config/flatpaks.list has no name in APP_NAMES of build/site-docs.py.")
        name = E(APP_NAMES[entry][0 if lang == "en" else 1])
        url = app_page(entry)
        if url:
            name = '<a href="' + E(url) + '">' + name + "</a>"
        rows.append("    <tr><td>" + name + "</td><td><code>" + E(entry) + "</code></td></tr>")
    table = "\n".join(['<div class="table-scroll">', '  <table class="apps-table">',
                       '    <thead><tr><th scope="col">' + t["default_name"] + '</th><th scope="col">' + t["default_id"] + "</th></tr></thead>",
                       "    <tbody>", *("  " + r for r in rows), "    </tbody>", "  </table>", "</div>"])
    inner = ('<div class="card prose">\n  <p>' + t["default_intro"] + "</p>\n" + indent(table, 2) + "\n</div>\n"
             + '<p class="note">' + t["default_copy"] + "</p>\n" + pre(default_apps_json(), 'data-default="apps.json"'))
    return section("default", "", t["default_head"], inner)


OVERVIEW = {
    "en": {
        "title": "The configuration files – Goldfish OS",
        "description": "How to set up the Goldfish OS installer stick: one small text file per topic, every file optional, with examples and an editor.",
        "h1": "The configuration files, <em>one per topic</em>.",
        "lead": "What you put on the installer stick: Wi-Fi, passwords, apps, bookmarks, wallpaper, rooms, printers, network drives and the school key of the classroom management. Every file is optional.",
        "intro_head": "One small file per topic, all optional",
        "intro": [
            "The settings for the devices are small text files (JSON) on the stick's drive <strong>GOLDFISH</strong>, one per topic. <strong>Every file is optional</strong>: without a file the default applies, or the feature stays off.",
            "The folder <code>examples</code> on every stick holds an example of each file. Copy the ones you need to the <strong>top level</strong> of the drive, next to <code>inventory.csv</code>, and change them with Notepad, TextEdit or any other text editor.",
        ],
        "editor_head": "Easier: the editor on each page",
        "editor": "Each file's page below has an editor next to its example: a form that checks the file with the same rules as the installer and downloads it. Nothing leaves your computer. All nine files in one page that works without a network: <code>examples/config-editor.html</code> on every stick.",
        "files_head": "The files",
        "rules_head": "Rules for every file",
        "rules": [
            "Only files at the top level of the GOLDFISH drive count; other files and folders are ignored.",
            "Texts in double quotes, <code>true</code>/<code>false</code> and numbers without quotes, a comma between entries but none after the last one, no comments.",
            "Every file starts with <code>\"version\": 1</code>.",
            "Unknown keys are refused, so that a typing error does not go unnoticed.",
            "The installer checks all files before it asks or erases anything. If a file cannot be used, it names the file, the line and the reason, and stops.",
        ],
        "later_head": "Changing the settings of installed devices",
        "later": [
            "Each device keeps its files, without <code>admin.json</code> and without the Wi-Fi password. The admin tool <strong>Device setup</strong> shows them, one page per topic, and changes the device name, the Wi-Fi, the admin password, the bookmarks and the wallpaper directly.",
            "Apps, rooms and printers, network drives and the school key change with the files on a stick: put the new files on an installer stick, sign in as <code>admin</code>, open <strong>Device setup</strong> and plug in the stick. Its page <strong>USB stick</strong> shows the stick and one switch per file on it; <strong>Apply</strong> there applies the files switched on, but never the device name of <code>device.json</code>. Only the files switched on are checked. Everything that is switched off or not on the stick stays as it is (without <code>network.json</code> the device keeps its Wi-Fi, without <code>admin.json</code> its admin password). To remove <code>apps.json</code>, <code>desktop.json</code>, <code>rooms.json</code>, <code>netdrives.json</code> or <code>classroom.json</code> from a device, press <strong>Reset</strong> on its page in <strong>Device setup</strong> (for the school key: <strong>Remove</strong>). If the stick's <code>device.json</code> sets <code>role</code>, that role is applied; otherwise the device keeps the role switched in <strong>Device setup</strong>.",
        ],
        "windows_head": "Editing the files on Windows",
        "windows": [
            "Open the files with Notepad (right-click, <em>Open with</em>). <strong>UTF-8</strong>, Notepad's default, is best; a file saved as \u201cUnicode\u201d (UTF-16) works too.",
            "If Windows hides file extensions, a copy may end up as <code>apps.json.txt</code>. That is fine: the installer reads it as <code>apps.json</code>. Upper or lower case in the name does not matter either.",
            "The wallpaper picture goes next to <code>desktop.json</code>, under the name the file gives, for example <code>wallpaper.jpg</code>.",
            "Eject the stick in Windows before you pull it, so that the files are written completely.",
        ],
    },
    "de": {
        "title": "Die Konfigurationsdateien – Goldfish OS",
        "description": "So wird der Installations-Stick von Goldfish OS eingerichtet: eine kleine Textdatei pro Thema, jede optional, mit Beispielen und einem Editor.",
        "h1": "Die Konfigurations&shy;dateien, <em>eine pro Thema</em>.",
        "lead": "Was auf den Installations-Stick gehört: WLAN, Passwörter, Apps, Lesezeichen, Hintergrundbild, Räume, Drucker, Netzlaufwerke und der Schulschlüssel der Klassenraum-Verwaltung. Jede Datei ist optional.",
        "intro_head": "Eine kleine Datei pro Thema, alle optional",
        "intro": [
            "Die Einstellungen für die Geräte sind kleine Textdateien (JSON) auf dem Laufwerk <strong>GOLDFISH</strong> des Sticks, eine pro Thema. <strong>Jede Datei ist optional</strong>: Ohne Datei gilt die Voreinstellung, oder die Funktion bleibt aus.",
            "Im Ordner <code>examples</code> auf jedem Stick liegt ein Beispiel jeder Datei. Die benötigten auf die <strong>oberste Ebene</strong> des Laufwerks kopieren, neben <code>inventory.csv</code>, und mit dem Editor, TextEdit oder einem anderen Texteditor anpassen.",
        ],
        "editor_head": "Einfacher: der Editor auf jeder Seite",
        "editor": "Jede Seite einer Datei unten hat neben ihrem Beispiel einen Editor: ein Formular, das die Datei mit denselben Regeln wie der Installer prüft und herunterlädt. Nichts verlässt den Computer. Alle neun Dateien in einer Seite, die ohne Netz funktioniert: <code>examples/config-editor.html</code> auf jedem Stick.",
        "files_head": "Die Dateien",
        "rules_head": "Regeln für jede Datei",
        "rules": [
            "Nur Dateien auf der obersten Ebene des Laufwerks GOLDFISH zählen; andere Dateien und Ordner werden nicht beachtet.",
            "Texte in doppelten Anführungszeichen, <code>true</code>/<code>false</code> und Zahlen ohne, ein Komma zwischen den Einträgen, aber keins nach dem letzten, keine Kommentare.",
            "Jede Datei beginnt mit <code>\"version\": 1</code>.",
            "Unbekannte Schlüssel werden abgelehnt, damit ein Tippfehler nicht unbemerkt bleibt.",
            "Der Installer prüft alle Dateien, bevor er etwas fragt oder löscht. Lässt sich eine Datei nicht verwenden, nennt er Datei, Zeile und Grund und hält an.",
        ],
        "later_head": "Die Einstellungen installierter Geräte ändern",
        "later": [
            "Jedes Gerät behält seine Dateien, ohne <code>admin.json</code> und ohne das WLAN-Passwort. Das Admin-Werkzeug <strong>Geräte-Einrichtung</strong> zeigt sie an, eine Seite pro Thema, und ändert Gerätename, WLAN, Admin-Passwort, Lesezeichen und Hintergrundbild direkt.",
            "Apps, Räume und Drucker, Netzlaufwerke und der Schulschlüssel ändern sich mit den Dateien auf einem Stick: die neuen Dateien auf einen Installations-Stick legen, als <code>admin</code> anmelden, <strong>Geräte-Einrichtung</strong> öffnen und den Stick einstecken. Ihre Seite <strong>USB-Stick</strong> zeigt den Stick und einen Schalter pro Datei darauf; <strong>Übernehmen</strong> dort übernimmt die eingeschalteten Dateien, aber nie den Gerätenamen aus <code>device.json</code>. Geprüft werden nur die eingeschalteten Dateien. Was ausgeschaltet ist oder nicht auf dem Stick liegt, bleibt, wie es ist (ohne <code>network.json</code> behält das Gerät sein WLAN, ohne <code>admin.json</code> sein Admin-Passwort). Um <code>apps.json</code>, <code>desktop.json</code>, <code>rooms.json</code>, <code>netdrives.json</code> oder <code>classroom.json</code> von einem Gerät zu entfernen, auf der jeweiligen Seite der <strong>Geräte-Einrichtung</strong> <strong>Zurücksetzen</strong> drücken (beim Schulschlüssel: <strong>Entfernen</strong>). Setzt die <code>device.json</code> des Sticks <code>role</code>, wird diese Rolle übernommen; sonst behält das Gerät die in der <strong>Geräte-Einrichtung</strong> eingestellte Rolle.",
        ],
        "windows_head": "Die Dateien unter Windows bearbeiten",
        "windows": [
            "Die Dateien mit dem Editor öffnen (Rechtsklick, <em>Öffnen mit</em>). Am besten als <strong>UTF-8</strong> speichern, die Voreinstellung des Editors; eine als \u201eUnicode\u201c (UTF-16) gespeicherte Datei geht auch.",
            "Blendet Windows Dateiendungen aus, heißt eine Kopie womöglich <code>apps.json.txt</code>. Das ist in Ordnung: Der Installer liest sie als <code>apps.json</code>. Groß- und Kleinschreibung im Namen spielen ebenfalls keine Rolle.",
            "Das Hintergrundbild gehört neben <code>desktop.json</code>, unter dem Namen, den die Datei nennt, zum Beispiel <code>wallpaper.jpg</code>.",
            "Den Stick in Windows auswerfen, bevor er abgezogen wird, damit die Dateien vollständig geschrieben sind.",
        ],
    },
}

# --- Layout ------------------------------------------------------------------------

CSP = ("default-src 'self'; img-src 'self'; style-src 'self'; script-src 'self'; "
       "base-uri 'none'; form-action 'none'")


def page_path(lang, topic):
    """The site path of a page: "config/", "de/config/apps/"."""
    return ("de/" if lang == "de" else "") + "config/" + (topic + "/" if topic else "")


def rel(from_path, to_path):
    """A relative link from the page at FROM_PATH to the site path TO_PATH."""
    depth = from_path.count("/")
    return "../" * depth + to_path if to_path or depth else "./"


def docs_nav(lang, here, current):
    """The documentation navigation for the page at site path HERE; CURRENT
    is the key of the page (install, overview, a topic, editor, teaching)."""
    ui = UI[lang]
    prefix = "de/" if lang == "de" else ""
    target = {"install": prefix + "install/", "overview": prefix + "config/",
              "teaching": prefix + "classroom/"}
    for t in TOPICS:
        target[t] = prefix + "config/" + t + "/"
    labels = dict(ui)
    for g in GUIDES:
        target[g["path"]] = prefix + g["path"]
        labels[g["path"]] = E(g["nav"][lang != "de"])
    out = ['<nav class="docs-nav" aria-label="' + ui["docs_nav"] + '">', '  <div class="wrap">']
    for group, items in NAV:
        out.append('    <div class="docs-group">')
        out.append('      <span class="docs-group-title">' + ui[group] + "</span>")
        out.append("      <ul>")
        for key, label in items:
            text = code(label) if label else labels[key]
            href = rel(here, target[key])
            if key == current:
                out.append('        <li><a href="' + href + '" aria-current="page">' + text + "</a></li>")
            else:
                out.append('        <li><a href="' + href + '">' + text + "</a></li>")
        out.append("      </ul>")
        out.append("    </div>")
    out += ["  </div>", "</nav>"]
    return "\n".join(out)


def page(lang, topic, title, description, h1, lead, body, editor=False, path=None):
    """A page of the configuration part (TOPIC), or, with PATH, the page at
    that site path (without "de/"), whose key in the navigation is PATH."""
    ui = UI[lang]
    if path is None:
        en_path, de_path = page_path("en", topic), page_path("de", topic)
    else:
        en_path, de_path, topic = path, "de/" + path, path
    here, other = (de_path, en_path) if lang == "de" else (en_path, de_path)
    root = rel(here, "")
    home = rel(here, "de/" if lang == "de" else "")
    head = [
        "<!DOCTYPE html>",
        '<html lang="' + lang + '" data-page-lang="' + lang + '"'
        + ('' if lang == "de" else ' data-de-href="' + rel(here, de_path) + '"') + ">",
        "<head>",
        '  <meta charset="utf-8">',
        '  <meta name="viewport" content="width=device-width, initial-scale=1">',
        '  <meta http-equiv="Content-Security-Policy" content="' + CSP + '">',
        '  <meta name="referrer" content="no-referrer">',
        "  <title>" + title + "</title>",
        '  <meta name="description" content="' + description + '">',
        '  <link rel="canonical" href="' + SITE + here + '">',
        '  <link rel="alternate" hreflang="en" href="' + SITE + en_path + '">',
        '  <link rel="alternate" hreflang="de" href="' + SITE + de_path + '">',
        '  <link rel="alternate" hreflang="x-default" href="' + SITE + en_path + '">',
        '  <link rel="icon" href="' + root + 'favicon.svg" type="image/svg+xml">',
        '  <link rel="icon" href="' + root + 'favicon-32.png" sizes="32x32" type="image/png">',
        '  <link rel="apple-touch-icon" href="' + root + 'apple-touch-icon.png">',
        '  <meta name="theme-color" content="#1B2B4B">',
        '  <link rel="stylesheet" href="' + root + 'assets/style.css">',
        '  <script src="' + root + 'assets/lang.js"></script>',
    ]
    if path is not None:
        head += ['  <script src="' + root + 'assets/lightbox.js" defer></script>']
    if editor:
        # The editor of this page's file (see build/config-editor.html.in for
        # the one with all files).
        head += [
            '  <link rel="stylesheet" href="' + root + 'assets/config-editor.css">',
            '  <script src="' + root + 'assets/config-core.js" defer></script>',
            '  <script src="' + root + 'assets/config-editor.js" defer></script>',
            '  <script src="' + root + 'assets/config-page.js" defer></script>',
        ]
    head += [
        "</head>",
        "<body>",
        '  <a class="skip-link" href="#main">' + ui["skip"] + "</a>",
        "",
        '  <div class="top">',
        '    <header class="wrap site-header">',
        '      <a class="brand" href="' + home + '" aria-label="' + ui["home"] + '">',
        '        <img src="' + root + 'img/logo-dark.svg" alt="Goldfish OS" width="160" height="44">',
        "      </a>",
        '      <div class="header-links">',
        '        <nav class="site-nav" aria-label="' + ui["main_nav"] + '">',
        '          <a href="' + rel(here, ("de/" if lang == "de" else "") + "install/") + '" aria-current="true">' + ui["docs"] + "</a>",
        '          <a href="' + home + '#download">' + ui["download"] + "</a>",
        "        </nav>",
        '        <nav class="lang-switch" aria-label="' + ui["language"] + '">',
    ]
    if lang == "en":
        head += ['          <a href="./" hreflang="en" lang="en" aria-current="page" data-set-lang="en">English</a>',
                 '          <a href="' + rel(here, other) + '" hreflang="de" lang="de" data-set-lang="de">Deutsch</a>']
    else:
        head += ['          <a href="' + rel(here, other) + '" hreflang="en" lang="en" data-set-lang="en">English</a>',
                 '          <a href="./" hreflang="de" lang="de" aria-current="page" data-set-lang="de">Deutsch</a>']
    head += [
        "        </nav>",
        "      </div>",
        "    </header>",
        "",
        '    <div class="wrap page-hero">',
        "      <h1>" + h1 + "</h1>",
        '      <p class="lead">' + lead + "</p>",
        "    </div>",
        "",
        '    <svg class="wave" viewBox="0 0 1440 80" preserveAspectRatio="none" aria-hidden="true"><path d="M0 48c120-24 240-36 360-24s240 48 360 48 240-36 360-48 240 0 360 24v32H0z"/></svg>',
        "  </div>",
        "",
        indent(docs_nav(lang, here, topic or "overview"), 2),
        "",
        '  <main id="main">',
    ]
    foot = [
        "  </main>",
        "",
        '  <footer class="site-footer">',
        '    <div class="wrap footer-grid">',
        "      <div>",
        '        <a class="brand" href="' + home + '" aria-label="' + ui["home"] + '">',
        "          <picture>",
        '            <source srcset="' + root + 'img/logo-dark.svg" media="(prefers-color-scheme: dark)">',
        '            <img src="' + root + 'img/logo.svg" alt="Goldfish OS" width="117" height="32">',
        "          </picture>",
        "        </a>",
        "        <p>" + ui["footer_licence"] + "</p>",
        "        <p>" + ui["footer_photo"] + "</p>",
        "        <p>" + ui["footer_privacy"] + "</p>",
        "      </div>",
        "      <ul>",
        '        <li><a href="' + REPO_URL + '">Repository</a></li>',
        '        <li><a href="' + REPO_URL + '/blob/main/docs/SPEC.md"' + (' hreflang="en"' if lang == "de" else "") + ">" + ui["spec"] + "</a></li>",
        '        <li><a href="' + REPO_URL + '/releases">Releases</a></li>',
        '        <li><a href="' + rel(here, other) + '" hreflang="' + ("en" if lang == "de" else "de") + '" lang="'
        + ("en" if lang == "de" else "de") + '" data-set-lang="' + ("en" if lang == "de" else "de") + '">' + ui["other"] + "</a></li>",
        "      </ul>",
        "    </div>",
        "  </footer>",
        "</body>",
        "</html>",
        "",
    ]
    return "\n".join(head) + "\n" + indent(body, 4) + "\n" + "\n".join(foot)


def indent(text, n):
    """TEXT indented by N spaces, except the lines inside <pre> (its
    content is shown as it is)."""
    pad, out, inside = " " * n, [], False
    for line in text.split("\n"):
        out.append(pad + line if line and not inside else line)
        if "<pre" in line and "</pre>" not in line:
            inside = True
        elif "</pre>" in line:
            inside = False
    return "\n".join(out)


def section(sid, eyebrow, heading, inner, cls="page-section"):
    return "\n".join([
        '<section class="' + cls + '" id="' + sid + '" aria-labelledby="' + sid + '-title">',
        '  <div class="wrap">',
        '    <div class="section-head">',
        ('      <span class="eyebrow">' + eyebrow + "</span>") if eyebrow else "",
        '      <h2 id="' + sid + '-title">' + heading + "</h2>",
        "    </div>",
        indent(inner, 4),
        "  </div>",
        "</section>",
    ]).replace("\n\n", "\n")


def paragraphs(items):
    return "\n".join("<p>" + p + "</p>" for p in items)


def pre(text, attr):
    return '<pre class="code" ' + attr + ">" + E(text.rstrip("\n"), quote=True) + "</pre>"


# --- The pages ---------------------------------------------------------------------

def message(topic, text, lang):
    """The installer's message for TEXT as TOPIC.json, in LANG."""
    name = topic + ".json"
    try:
        doc = goldfish_config.parse(name, text.encode())
        problems = goldfish_config.check_document(topic, doc)
    except goldfish_config.ConfigError as error:
        problems = error.problems
    if not problems:
        raise SystemExit(f"site-docs: the mistake for {name} is no mistake:\n{text}")
    return problems[0].text(lang == "de")


def example(topic):
    with open(os.path.join(EXAMPLES, topic + ".json"), encoding="utf-8") as f:
        return f.read()


def topic_page(lang, topic):
    ui, t = UI[lang], T[topic][lang]
    name = topic + ".json"
    parts = []
    purpose = paragraphs(t["purpose"]) + '\n<p class="without"><b>' + ui["without"] + "</b> " + t["without"] + "</p>"
    parts.append(section("purpose", name, ui["purpose"], '<div class="card prose">\n' + indent(purpose, 2) + "\n</div>"))
    if topic == "apps":
        parts.append(default_section(lang))
    for number, (heading, items) in enumerate(t.get("sections", [])):
        parts.append(section("more-" + str(number + 1), "", heading, '<div class="card prose">\n' + indent(paragraphs(items), 2) + "\n</div>"))
    parts.append(section("minimal", "", ui["minimal"], pre(T[topic]["minimal"], 'data-minimal="' + name + '"')))
    rows = []
    for key, kind, desc, default in t["keys"]:
        rows.append('  <div><dt><code>' + E(key) + '</code> <span class="type">' + kind + "</span></dt><dd>" + desc
                    + ' <span class="default">' + ui["default"] + " " + default + "</span></dd></div>")
    keys = '<dl class="keys" data-file="' + name + '">\n' + "\n".join(rows) + "\n</dl>"
    if t.get("extra_keys"):
        keys += '\n<p class="note">' + t["extra_keys"] + "</p>"
    parts.append(section("keys", "", ui["keys"], keys))
    parts.append(section("example", "", ui["full"],
                         '<p class="note">' + ui["on_stick"] + ": <code>examples/" + name + "</code></p>\n"
                         + pre(example(topic), 'data-example="' + name + '"') + "\n"
                         + '<h3 id="editor">' + ui["editor_head"] + "</h3>\n"
                         + "<p>" + ui["editor_intro"] + "</p>\n"
                         + '<div class="gf-editor ge-panel" data-editor="' + topic + '"></div>'))
    mistakes = []
    for words, text in T[topic]["mistakes"]:
        mistakes += ['<div class="mistake card">', "  <h3>" + E(words[lang]) + "</h3>",
                     "  " + pre(text, 'data-mistake="' + name + '"'),
                     '  <p class="message"><b>' + ui["message"] + ":</b> <samp>" + E(message(topic, text, lang)) + "</samp></p>",
                     "</div>"]
    parts.append(section("mistakes", "", ui["mistakes"], '<div class="mistakes">\n' + indent("\n".join(mistakes), 2) + "\n</div>"))
    index = TOPICS.index(topic)
    nxt = TOPICS[index + 1] if index + 1 < len(TOPICS) else None
    links = ['<a href="../">' + ui["back"] + "</a>"]
    if nxt:
        links.append(ui["next"] + ' <a href="../' + nxt + '/">' + code(nxt + ".json") + "</a>")
    parts.append('<div class="wrap docs-pager">\n  <p>' + " · ".join(links) + "</p>\n  <p class=\"note\">" + ui["readme_note"] + "</p>\n</div>")
    title = name + " – " + t["title"] + " – Goldfish OS"
    return page(lang, topic, E(title), E(t["lead"], quote=True), "<code>" + name + "</code> " + t["title"], t["lead"],
                "\n\n".join(parts), editor=True)


def overview_page(lang):
    ui, o = UI[lang], OVERVIEW[lang]
    parts = []
    intro = paragraphs(o["intro"])
    parts.append(section("package", "", o["intro_head"], '<div class="card prose">\n' + indent(intro, 2) + "\n</div>"))
    parts.append(section("editor", "", o["editor_head"], '<div class="callout">\n  <p>' + o["editor"] + "</p>\n</div>"))
    cards = []
    for topic in TOPICS:
        t = T[topic][lang]
        cards.append('<li class="card" id="' + topic + '"><a href="' + topic + '/"><code>' + topic + '.json</code></a><span>' + t["title"]
                     + '</span><span class="without"><b>' + ui["without"] + "</b> " + t["without"] + "</span></li>")
    parts.append(section("files", "", o["files_head"], '<ul class="config-overview">\n' + indent("\n".join(cards), 2) + "\n</ul>\n"
                         + '<div class="callout">\n  <h3>' + o["rules_head"] + "</h3>\n  <ul>\n"
                         + "\n".join("    <li>" + r + "</li>" for r in o["rules"]) + "\n  </ul>\n</div>"))
    parts.append(section("later", "", o["later_head"], '<div class="card prose">\n' + indent(paragraphs(o["later"]), 2) + "\n</div>"))
    parts.append(section("windows", "", o["windows_head"], '<div class="card prose">\n  <ul>\n'
                         + "\n".join("    <li>" + w + "</li>" for w in o["windows"]) + "\n  </ul>\n</div>\n<p class=\"note\">"
                         + ui["readme_note"] + "</p>", cls="page-section fork"))
    return page(lang, None, o["title"], o["description"], o["h1"], o["lead"], "\n\n".join(parts))


def webp_size(path):
    """(width, height) of a WebP file, read from its header."""
    with open(path, "rb") as f:
        head = f.read(30)
    if head[:4] != b"RIFF" or head[8:12] != b"WEBP":
        raise SystemExit(f"site-docs: {path} is not a WebP file.")
    kind = head[12:16]
    if kind == b"VP8 ":
        width, height = struct.unpack("<HH", head[26:30])
        return width & 0x3FFF, height & 0x3FFF
    if kind == b"VP8L":
        bits = struct.unpack("<I", head[21:25])[0]
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if kind == b"VP8X":
        return (int.from_bytes(head[24:27], "little") + 1, int.from_bytes(head[27:30], "little") + 1)
    raise SystemExit(f"site-docs: {path} has an unknown WebP format.")


def guide_shot(lang, here, shot, images=GUIDE_IMAGES):
    """A picture of a guide: the files site/img/server/NAME-WIDTH.webp (or in
    the guide's own folder IMAGES), the widest one behind the link."""
    en = lang != "de"
    found = {}
    for f in glob.glob(os.path.join(REPO, "site", images, shot["img"] + "-*.webp")):
        width = f[len(os.path.join(REPO, "site", images, shot["img"])) + 1:-5]
        if width.isdigit():
            found[int(width)] = webp_size(f)
    if not found:
        raise SystemExit(f"site-docs: no picture site/{images}{shot['img']}-*.webp "
                         "(build/site-shots.py makes them).")
    base = rel(here, images) + shot["img"] + "-"
    widths = sorted(found)
    shown = 800 if 800 in found else widths[-1]
    img = '<img src="' + base + str(shown) + '.webp"'
    if len(widths) > 1:
        img += (' srcset="' + ", ".join(base + str(w) + ".webp " + str(w) + "w" for w in widths) + '"'
                ' sizes="(max-width: 48rem) calc(100vw - 5rem), ' + ("20rem" if shot.get("narrow") else "36rem") + '"')
    img += (' width="' + str(found[shown][0]) + '" height="' + str(found[shown][1]) + '" loading="lazy" alt="'
            + E(shot["alt"][en]) + '">')
    return "\n".join([
        '<figure class="shot' + (" narrow" if shot.get("narrow") else "") + '">',
        '  <a class="zoom" href="' + base + str(widths[-1]) + '.webp" data-zoom="' + UI[lang]["zoom_group"] + '">',
        "    " + img,
        "  </a>",
        "  <figcaption>" + shot["caption"][en] + "</figcaption>",
        "</figure>",
    ])


def guide_page(lang, guide):
    """A guide with pictures from its file in build/site-guides/."""
    en = lang != "de"
    here = ("de/" if lang == "de" else "") + guide["path"]
    images = guide_images(guide)
    peers = [g for g in GUIDES if guide_group(g) == guide_group(guide)]

    def text(pair):
        # {home}: the start page in this language, {site}: the site's root,
        # {server}: the overview page of the school server.
        return (pair[en].replace("{home}", rel(here, "de/" if lang == "de" else ""))
                .replace("{server}", rel(here, ("de/" if lang == "de" else "") + "server/"))
                .replace("{classroom}", rel(here, ("de/" if lang == "de" else "") + "classroom/"))
                .replace("{site}", rel(here, "")).replace("{lang}", lang))

    body = []
    for number, part in enumerate(guide["sections"]):
        inner = []
        if "intro" in part:
            inner.append("<p>" + text(part["intro"]) + "</p>")
        if "steps" in part:
            inner.append('<ol class="install-steps">')
            for step in part["steps"]:
                shots = step.get("shots", [])
                tag = (' <span class="optional">' + text(step["tag"]) + "</span>") if "tag" in step else ""
                inner.append('  <li class="card' + ("" if shots else " text-only") + '" id="' + step["id"] + '">')
                inner += ["    <div>", "      <h3>" + text(step["title"]) + tag + "</h3>",
                          indent(text(step["text"]), 6), "    </div>"]
                if len(shots) == 1:
                    inner.append(indent(guide_shot(lang, here, shots[0], images), 4))
                elif shots:
                    inner += ["    <div>"] + [indent(guide_shot(lang, here, s, images), 6) for s in shots] + ["    </div>"]
                inner.append("  </li>")
            inner.append("</ol>")
        if "cards" in part:
            inner.append('<div class="next-steps">')
            for card in part["cards"]:
                inner += ['  <div class="card">', "    <h3>" + text(card["title"]) + "</h3>"]
                for shot in card.get("shots", []):
                    inner.append(indent(guide_shot(lang, here, shot, images), 4))
                inner += [indent(text(card["text"]), 4), "  </div>"]
            inner.append("</div>")
        if part.get("pages"):
            # One card per other guide, in their order.
            inner.append('<div class="next-steps">')
            for other in peers:
                if other is not guide:
                    inner += ['  <div class="card">',
                              '    <h3><a href="' + rel(here, ("de/" if lang == "de" else "") + other["path"]) + '">'
                              + E(other["nav"][en]) + "</a></h3>",
                              "    <p>" + other["summary"][en] + "</p>", "  </div>"]
            inner.append("</div>")
        if "callout" in part:
            inner += ['<div class="callout">', indent(text(part["callout"]), 2), "</div>"]
        if "note" in part:
            inner.append('<p class="note">' + text(part["note"]) + "</p>")
        following = peers[peers.index(guide) + 1:]
        if number == len(guide["sections"]) - 1 and following and guide is not peers[0]:
            inner.append('<p class="note">' + UI[lang]["next"] + ' <a href="'
                         + rel(here, ("de/" if lang == "de" else "") + following[0]["path"]) + '">'
                         + E(following[0]["nav"][en]) + "</a></p>")
        body.append(section(part["id"], text(part["eyebrow"]) if "eyebrow" in part else "", text(part["heading"]),
                            "\n".join(inner), "page-section fork" if part.get("fork") else "page-section"))
    return page(lang, None, text(guide["title"]), text(guide["description"]), text(guide["h1"]),
                text(guide["lead"]), "\n\n".join(body), path=guide["path"])


def csp_of(page_text):
    """The Content-Security-Policy of the editor with all files: nothing but
    its own inline scripts and styles, by their hashes."""
    def hashes(blocks):
        return " ".join("'sha256-" + base64.b64encode(hashlib.sha256(b.encode()).digest()).decode() + "'" for b in blocks)
    scripts = re.findall(r"<script[^>]*>(.*?)</script>", page_text, re.S)
    styles = re.findall(r"<style[^>]*>(.*?)</style>", page_text, re.S)
    return (f"default-src 'none'; script-src {hashes(scripts)}; style-src {hashes(styles)}; "
            "img-src data:; base-uri 'none'; form-action 'none'")


def editor_page():
    """installer/stick/config-editor.html: build/config-editor.html.in with the shared
    parts inlined (<!-- inline: PATH --> becomes the file in a <script> or
    <style> element) and its Content-Security-Policy."""
    with open(EDITOR_TEMPLATE, encoding="utf-8") as f:
        text = f.read()

    def inline(match):
        path = match.group(1)
        with open(os.path.join(REPO, path), encoding="utf-8") as f:
            content = f.read()
        if "</script" in content or "</style" in content:
            raise SystemExit(f"site-docs: {path} cannot be inlined (it contains </script or </style).")
        name = os.path.splitext(os.path.basename(path))[0].replace("config-", "goldfish-")
        if path.endswith(".css"):
            return '<style id="' + name + '-css">\n' + content + "  </style>"
        return '<script id="' + name + '">\n' + content + "  </script>"
    text = re.sub(r"<!-- inline: (\S+) -->", inline, text)
    return text.replace("@CSP@", csp_of(text))


def outputs():
    """{path: text} of every page this script writes."""
    files = {EDITOR_PAGE: editor_page()}
    for lang in ("en", "de"):
        base = os.path.join(REPO, "site", *(["de"] if lang == "de" else []), "config")
        files[os.path.join(base, "index.html")] = overview_page(lang)
        for topic in TOPICS:
            files[os.path.join(base, topic, "index.html")] = topic_page(lang, topic)
        for guide in GUIDES:
            files[os.path.join(REPO, "site", *(["de"] if lang == "de" else []), guide["path"], "index.html")] = guide_page(lang, guide)
        # The pages written by hand get the navigation in their marked part.
        for folder, key in HANDWRITTEN:
            hand = os.path.join(REPO, "site", *(["de"] if lang == "de" else []), folder, "index.html")
            with open(hand, encoding="utf-8") as f:
                text = f.read()
            start, end = "<!-- docs-nav -->\n", "  <!-- /docs-nav -->"
            a, b = text.find(start), text.find(end)
            if a < 0 or b < 0:
                raise SystemExit(f"site-docs: {hand} has no <!-- docs-nav --> ... <!-- /docs-nav --> part.")
            nav = indent(docs_nav(lang, ("de/" if lang == "de" else "") + folder + "/", key), 2) + "\n"
            files[hand] = text[:a + len(start)] + nav + text[b:]
    return files


def main():
    check = "--check" in sys.argv[1:]
    stale = []
    for path, text in outputs().items():
        try:
            with open(path, encoding="utf-8") as f:
                current = f.read()
        except FileNotFoundError:
            current = None
        if current == text:
            continue
        if check:
            stale.append(os.path.relpath(path, REPO))
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            print("wrote", os.path.relpath(path, REPO))
    if stale:
        sys.exit("These pages are not up to date; run python3 build/site-docs.py:\n  " + "\n  ".join(stale))


if __name__ == "__main__":
    main()
