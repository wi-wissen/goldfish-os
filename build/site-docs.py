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
import json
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
HANDWRITTEN = [("install", "install")]
EDITOR_PAGE = os.path.join(REPO, "installer/stick/config-editor.html")
# The guides with pictures: one file per page, each defines PAGE (see
# build/site-guides/README.md). Texts are pairs (German, English).
GUIDE_DIR = os.path.join(REPO, "build/site-guides")
GUIDES = sorted((runpy.run_path(f)["PAGE"] for f in glob.glob(os.path.join(GUIDE_DIR, "*.py"))),
                key=lambda g: g["order"])
GUIDE_IMAGES = "img/server/"


def guide_group(guide):
    """The group of the navigation a guide belongs to: "server" (the
    default), "classroom" or "install" (its key "group")."""
    return guide.get("group", "server")


def guide_images(guide):
    """The folder of a guide's pictures under site/ (its key "images")."""
    return guide.get("images", GUIDE_IMAGES)

APP_LIST = os.path.join(REPO, "config/flatpaks.list")
SITE = "https://goldfish-os.de/"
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
        "group_classroom": "In the classroom",
        "group_server": "School server", "zoom_group": "server",
        "install": "Step by step", "overview": "Overview",
        "purpose": "What it is for", "minimal": "The smallest useful file", "full": "Full example",
        "keys": "Every key", "mistakes": "Common mistakes", "message": "The message",
        "without": "Without the file:", "default": "Default:", "on_stick": "On the stick",
        "next": "Next:", "back": "All files",
        "editor_head": "Change it in the editor",
        "editor_intro": "Change the example above in the form, or open your own file. The editor checks the file with the installer's rules while you type. When it is fine, you can download it. Nothing leaves your browser.",
        "footer_licence": "Goldfish OS is open source under the GPL-3.0-or-later licence and built on Fedora Silverblue with GNOME.",
        "footer_photo": 'Wallpaper: <a href="https://www.pexels.com/de-de/foto/lebendiger-eisvogel-thront-auf-einem-moosigen-ast-28400414/">Siegfried Poepperl</a>.',
        "footer_privacy": "This website uses no cookies, no tracking and no external services.",
        "spec": "Specification", "other": "Deutsche Version",
        "readme_note": 'Technical details are in the <a href="' + REPO_URL + '#the-configuration-package">README on GitHub</a>.',
    },
    "de": {
        "skip": "Zum Inhalt springen", "home": "Goldfish OS – Startseite", "docs": "Dokumentation", "download": "Download",
        "language": "Sprache", "main_nav": "Hauptmenü", "docs_nav": "Dokumentation",
        "group_install": "Installation", "group_config": "Konfiguration",
        "group_classroom": "Im Unterricht",
        "group_server": "Schulserver", "zoom_group": "server",
        "install": "Schritt für Schritt", "overview": "Überblick",
        "purpose": "Wofür", "minimal": "Die kleinste sinnvolle Datei", "full": "Vollständiges Beispiel",
        "keys": "Alle Schlüssel", "mistakes": "Häufige Fehler", "message": "Die Meldung",
        "without": "Ohne die Datei:", "default": "Voreinstellung:", "on_stick": "Auf dem Stick",
        "next": "Weiter:", "back": "Alle Dateien",
        "editor_head": "Im Editor ändern",
        "editor_intro": "Das Beispiel oben im Formular ändern oder eine eigene Datei öffnen. Der Editor prüft die Datei beim Tippen mit den Regeln des Installers. Ist sie in Ordnung, lässt sie sich herunterladen. Nichts verlässt den Browser.",
        "footer_licence": "Goldfish OS ist Open Source unter der Lizenz GPL-3.0-or-later und basiert auf Fedora Silverblue mit GNOME.",
        "footer_photo": 'Hintergrundbild: <a href="https://www.pexels.com/de-de/foto/lebendiger-eisvogel-thront-auf-einem-moosigen-ast-28400414/">Siegfried Poepperl</a>.',
        "footer_privacy": "Diese Website verwendet keine Cookies, kein Tracking und keine externen Dienste.",
        "spec": "Spezifikation (Englisch)", "other": "English version",
        "readme_note": 'Technische Einzelheiten stehen in der <a href="' + REPO_URL + '#the-configuration-package" hreflang="en">README auf GitHub</a> (Englisch).',
    },
}

# The documentation navigation: groups of (key, label key or text). A later
# part of the documentation is one more group here.
NAV = [
    ("group_install", [("install", None)] + [(g["path"], None) for g in GUIDES if guide_group(g) == "install"]),
    ("group_config", [("overview", None)] + [(t, t + ".json") for t in TOPICS]),
    ("group_classroom", [(g["path"], None) for g in GUIDES if guide_group(g) == "classroom"]),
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
            "Every device is named <code>&lt;room&gt;-&lt;number&gt;</code>, for example <code>r204-07</code>. With <code>device.json</code> on the stick the installer takes room and number from the file and does not ask for them.",
            "<strong>Use the file only on a stick for one single device.</strong> Every device installed from that stick gets the same name. For a whole room, leave the file out. The installer then asks for room and number on every device. With <a href=\"../rooms/\"><code>rooms.json</code></a> it shows the school's rooms above the question.",
        ],
        "without": "The installer asks for room and number on every device.",
        "keys": [
            ("room", "text", "Letters a-z and digits. Upper case becomes lower case.", "required"),
            ("number", "text", "Letters a-z and digits. Room and number together have at most 62 characters.", "required"),
            ("role", "text", "<code>\"teacher\"</code> makes the device the teacher PC of its room. There the app <em>Classroom</em> of the <a href=\"../../classroom/\">classroom management</a> opens without a password, and the device has no tile in it. <code>\"pupil\"</code> is for every other device. The switch <em>Teacher PC</em> in Device setup does the same.", "<code>\"pupil\"</code>"),
            ("server", "true/false", "<code>true</code> makes the device the <a href=\"../server/\">school server</a>. <code>false</code> keeps it from taking the role by the name in <code>server.json</code>. The switch <em>School server</em> on the page <em>Server</em> of Device setup does the same.", "the name in <code>server.json</code>"),
            ("cache", "true/false", "<code>true</code> makes the device a cache. It keeps the system image and the apps ready for the other devices. The other devices ask the cache of their own room first, then another one and last the internet. A web filter then has to let the <a href=\"https://github.com/wi-wissen/goldfish-os#school-web-filter\">hosts of the system and the apps</a> through only for the cache device. The switch <em>Cache updates</em> in Device setup does the same. <a href=\"../../server/cache/\">Cache updates, step by step</a>.", "<code>false</code>"),
            ("login", "text", "What the device shows at the start. <code>\"automatic\"</code> signs the shared account in by itself. <code>\"screen\"</code> shows the login screen. There a click on <em>Schule</em> signs in without a password. The account <code>admin</code> and accounts the school added ask for their password. <em>At the start</em> in Device setup does the same.", "<code>\"automatic\"</code>"),
            ("daily_restart", "text", "Whether the device restarts for a new day. <code>\"school\"</code> follows <a href=\"../desktop/\"><code>desktop.json</code></a>, which the school server hands out. <code>\"on\"</code> and <code>\"off\"</code> apply to this device whatever the school says, for example <code>\"off\"</code> for a device that works through the night. <em>Restart for a new day</em> in Device setup does the same.", "<code>\"school\"</code>"),
            ("keep_files", "object", "Whether files somebody saved only in the shared account are kept for a few days after it signed out. <code>keep</code> is <code>\"on\"</code>, <code>\"off\"</code> or <code>\"school\"</code>, which follows <a href=\"../desktop/\"><code>desktop.json</code></a>. The limits <code>session_mb</code>, <code>days</code> and <code>disk_percent</code> are explained there.", "<code>{\"keep\": \"school\"}</code>"),
            ("updates", "text", "The update channel. <code>\"stable\"</code> gets a new version once it has been released as stable. <code>\"testing\"</code> gets every new version that passed the automatic tests in virtual machines, a few days earlier. A version such as <code>\"2026.12.20.1\"</code> keeps the device on exactly that version. A device paired with a <a href=\"../server/\">school server</a> follows the channel set there. The group <em>Updates</em> on the page <em>Device</em> of Device setup does the same.", "<code>\"stable\"</code>, from the stick of a pre-release <code>\"testing\"</code>"),
        ],
    },
    "de": {
        "title": "Raum und Nummer eines Geräts",
        "lead": "Gibt einem Gerät seinen Namen, damit der Installer nicht danach fragt.",
        "purpose": [
            "Jedes Gerät heißt <code>&lt;Raum&gt;-&lt;Nummer&gt;</code>, zum Beispiel <code>r204-07</code>. Liegt <code>device.json</code> auf dem Stick, nimmt der Installer Raum und Nummer aus der Datei und fragt nicht danach.",
            "<strong>Die Datei nur auf einem Stick für ein einzelnes Gerät verwenden.</strong> Jedes Gerät, das von diesem Stick installiert wird, bekommt denselben Namen. Für einen ganzen Raum die Datei weglassen. Dann fragt der Installer auf jedem Gerät nach Raum und Nummer. Mit <a href=\"../rooms/\"><code>rooms.json</code></a> zeigt er über der Frage die Räume der Schule.",
        ],
        "without": "Der Installer fragt auf jedem Gerät nach Raum und Nummer.",
        "keys": [
            ("room", "Text", "Buchstaben a-z und Ziffern. Großbuchstaben werden klein.", "Pflicht"),
            ("number", "Text", "Buchstaben a-z und Ziffern. Raum und Nummer haben zusammen höchstens 62 Zeichen.", "Pflicht"),
            ("role", "Text", "<code>\"teacher\"</code> macht das Gerät zum Lehrerrechner seines Raums. Dort öffnet sich die App <em>Klassenraum</em> der <a href=\"../../classroom/\">Klassenraum-Verwaltung</a> ohne Passwort, und das Gerät hat darin keine Kachel. <code>\"pupil\"</code> gilt für jedes andere Gerät. Dasselbe bewirkt der Schalter <em>Lehrerrechner</em> in der Geräte-Einrichtung.", "<code>\"pupil\"</code>"),
            ("server", "true/false", "<code>true</code> macht das Gerät zum <a href=\"../server/\">Schulserver</a>. <code>false</code> verhindert, dass es die Rolle über den Namen in <code>server.json</code> übernimmt. Dasselbe bewirkt der Schalter <em>Schulserver</em> auf der Seite <em>Server</em> der Geräte-Einrichtung.", "der Name in <code>server.json</code>"),
            ("cache", "true/false", "<code>true</code> macht das Gerät zum Zwischenspeicher. Es hält System-Image und Apps für die anderen Geräte bereit. Die anderen Geräte fragen zuerst den Zwischenspeicher ihres Raums, dann einen anderen und zuletzt das Internet. Ein Webfilter muss die <a href=\"https://github.com/wi-wissen/goldfish-os#school-web-filter\" hreflang=\"en\">Hosts des Systems und der Apps</a> dann nur für das Gerät mit dem Zwischenspeicher durchlassen. Dasselbe bewirkt der Schalter <em>Updates zwischenspeichern</em> in der Geräte-Einrichtung. <a href=\"../../server/cache/\">Updates zwischenspeichern, Schritt für Schritt</a>.", "<code>false</code>"),
            ("login", "Text", "Was das Gerät beim Start zeigt. <code>\"automatic\"</code> meldet das gemeinsame Konto von selbst an. <code>\"screen\"</code> zeigt den Anmeldebildschirm. Dort meldet ein Klick auf <em>Schule</em> ohne Passwort an. Das Konto <code>admin</code> und Konten, die die Schule angelegt hat, fragen nach ihrem Passwort. Dasselbe bewirkt <em>Beim Start</em> in der Geräte-Einrichtung.", "<code>\"automatic\"</code>"),
            ("daily_restart", "Text", "Ob das Gerät für einen neuen Tag neu startet. <code>\"school\"</code> folgt der <a href=\"../desktop/\"><code>desktop.json</code></a>, die der Schulserver verteilt. <code>\"on\"</code> (ein) und <code>\"off\"</code> (aus) gelten für dieses Gerät, egal was die Schule vorgibt, zum Beispiel <code>\"off\"</code> für ein Gerät, das nachts durcharbeitet. Dasselbe bewirkt <em>Für einen neuen Tag neu starten</em> in der Geräte-Einrichtung.", "<code>\"school\"</code>"),
            ("keep_files", "Objekt", "Ob Dateien, die jemand nur im gemeinsamen Konto gespeichert hat, nach dem Abmelden ein paar Tage aufgehoben werden. <code>keep</code> ist <code>\"on\"</code> (ein), <code>\"off\"</code> (aus) oder <code>\"school\"</code>: Dann gilt die <a href=\"../desktop/\"><code>desktop.json</code></a>. Dort stehen auch die Grenzen <code>session_mb</code>, <code>days</code> und <code>disk_percent</code>.", "<code>{\"keep\": \"school\"}</code>"),
            ("updates", "Text", "Der Update-Kanal. <code>\"stable\"</code> bekommt eine neue Version, sobald sie als stabil freigegeben ist. <code>\"testing\"</code> bekommt jede neue Version, die die automatischen Tests in virtuellen Maschinen bestanden hat, einige Tage früher. Eine Version wie <code>\"2026.12.20.1\"</code> hält das Gerät genau auf dieser Version. Ein mit dem <a href=\"../server/\">Schulserver</a> verbundenes Gerät folgt dem dort eingestellten Kanal. Dasselbe bewirkt die Gruppe <em>Updates</em> auf der Seite <em>Gerät</em> der Geräte-Einrichtung.", "<code>\"stable\"</code>, vom Stick einer Vorabversion <code>\"testing\"</code>"),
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
            "The file names the Wi-Fi the devices join. WPA2 or WPA3 personal works, that is one password for everyone, and so does an open Wi-Fi. Wi-Fi with a username per person (802.1X, \"Enterprise\") does not work.",
            "The Wi-Fi password is in this file. Without <code>password</code> the installer asks for it on every device. <strong>With the password the file is secret. Keep the stick in a safe place.</strong> The device keeps its copy of the file without the password. The password is only in the Wi-Fi connection, which only the system can read. A device with a TPM 2.0 stores the password encrypted. A removed disk then does not give it away.",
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
            "Die Datei nennt das WLAN, mit dem sich die Geräte verbinden. Es geht WPA2 oder WPA3 Personal, also ein Passwort für alle, oder ein offenes WLAN. Ein WLAN mit eigenem Benutzernamen pro Person (802.1X, „Enterprise“) geht nicht.",
            "Das WLAN-Passwort steht in dieser Datei. Ohne <code>password</code> fragt der Installer auf jedem Gerät danach. <strong>Mit dem Passwort ist die Datei geheim. Den Stick sicher aufbewahren.</strong> Das Gerät behält seine Kopie der Datei ohne das Passwort. Das Passwort steht nur in der WLAN-Verbindung, und die kann nur das System lesen. Ein Gerät mit TPM 2.0 speichert das Passwort verschlüsselt. Eine ausgebaute Festplatte verrät es dann nicht.",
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
        "title": "Passwords",
        "lead": "The main password and the admin password, so that the installer does not ask for them on every device.",
        "purpose": [
            "<code>root_password</code> is the <strong>main password</strong>. It opens everything: device name, Wi-Fi, printers, school server, accounts and the boot menu. It belongs in the safe.",
            "<code>password</code> is the <strong>admin password</strong> for teaching. It opens the wallpaper, the bookmarks, the apps, the app <em>Classroom</em> and updates. On the school server it opens the device list and new passwords for pupils.",
            "The device never stores the passwords as a file, never shows them and never logs them. They are only on this stick. <strong>Keep the stick in a safe place</strong>, and delete the file when all devices are installed.",
        ],
        "without": "The installer asks for both passwords on every device. If only one is in the file, it asks for the other.",
        "keys": [
            ("password", "text", "The admin password (account <code>admin</code>). At least 12 characters. The example value <code>change-me</code> is refused.", "the installer asks"),
            ("root_password", "text", "The main password (user <code>root</code>, also in the boot menu). At least 12 characters, different from the admin password.", "the installer asks"),
        ],
    },
    "de": {
        "title": "Passwörter",
        "lead": "Hauptpasswort und Admin-Passwort, damit der Installer nicht auf jedem Gerät danach fragt.",
        "purpose": [
            "<code>root_password</code> ist das <strong>Hauptpasswort</strong>. Es öffnet alles: Gerätename, WLAN, Drucker, Schulserver, Konten und das Bootmenü. Es gehört in den Tresor.",
            "<code>password</code> ist das <strong>Admin-Passwort</strong> für den Unterricht. Es öffnet Hintergrundbild, Lesezeichen, Apps, die App <em>Klassenraum</em> und Updates. Am Schulserver öffnet es die Geräteliste und neue Passwörter für Schüler:innen.",
            "Das Gerät speichert die Passwörter nie als Datei, zeigt sie nie an und protokolliert sie nie. Sie stehen nur auf diesem Stick. <strong>Den Stick sicher aufbewahren</strong> und die Datei löschen, wenn alle Geräte installiert sind.",
        ],
        "without": "Der Installer fragt auf jedem Gerät nach beiden Passwörtern. Steht nur eines in der Datei, fragt er nach dem anderen.",
        "keys": [
            ("password", "Text", "Das Admin-Passwort (Konto <code>admin</code>). Mindestens 12 Zeichen. Der Beispielwert <code>change-me</code> wird abgelehnt.", "der Installer fragt"),
            ("root_password", "Text", "Das Hauptpasswort (Benutzer <code>root</code>, auch im Bootmenü). Mindestens 12 Zeichen, anders als das Admin-Passwort.", "der Installer fragt"),
        ],
    },
    "minimal": '{\n  "version": 1,\n  "password": "Choose-a-good-one-42",\n  "root_password": "And-a-long-one-for-the-safe"\n}\n',
    "mistakes": [
        ({"en": "The example password left in", "de": "Das Beispielpasswort nicht geändert"},
         '{\n  "version": 1,\n  "password": "change-me"\n}\n'),
        ({"en": "A password that is too short", "de": "Ein zu kurzes Passwort"},
         '{\n  "version": 1,\n  "password": "school-2026"\n}\n'),
        ({"en": "Twice the same password", "de": "Zweimal dasselbe Passwort"},
         '{\n  "version": 1,\n  "password": "Choose-a-good-one-42",\n  "root_password": "Choose-a-good-one-42"\n}\n'),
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
            "<strong>Keep the default and change it:</strong> <code>add</code> names apps that come on top. <code>remove</code> names apps of the default list to leave out. The rest follows the default list, also when a later version of Goldfish OS changes it.",
            "<strong>Write the whole list yourself:</strong> <code>apps</code> is the complete list. The devices install exactly these apps. Copy the default list below as a start and change it.",
        ],
        "default_head": "The default list",
        "default_intro": "Without <code>apps.json</code> every device installs these apps. To leave one out, put its ID under <code>remove</code>, for example for Secrets: <code>\"remove\": [\"org.gnome.World.Secrets\"]</code>.",
        "default_copy": "The same list as a complete <code>apps.json</code> with <code>apps</code>, to copy and change:",
        "default_name": "App", "default_id": "ID",
        "sections": [
            ("Flatpak and Flathub", [
                "The apps are <strong>Flatpaks</strong>. A Flatpak runs the same on every Linux and is kept apart from the rest of the system. Most Flatpaks come from <a href=\"https://flathub.org\"><strong>Flathub</strong></a>, the central app store for Linux. Flathub has more than 3,000 free apps, from school software to graphics, music and programming. Goldfish OS can install any app from Flathub.",
            ]),
            ("Finding an app and its ID", [
                "Search for the app on <a href=\"https://flathub.org\">flathub.org</a> and open its page. The <strong>app ID</strong> is the last part of the address. The page of the GNOME calculator has the address <code>flathub.org/apps/org.gnome.Calculator</code>. Its ID is <code>org.gnome.Calculator</code>. Copy the ID exactly, with upper and lower case.",
            ]),
            ("Apps from outside Flathub", [
                "Some apps exist only elsewhere, as a <code>.flatpakref</code> file. Then put the <code>https://</code> address of that file in the list instead of an ID, for example <code>https://dl.flatpark.org/app.concat.editor.flatpakref</code>. Concat is preinstalled this way.",
            ]),
            ("Good to know", [
                "The device uninstalls apps that are no longer in the list. The installer checks that Flathub and every <code>.flatpakref</code> address can be reached before it erases anything. The device downloads the apps at its first start, about 2.5 GB for the default list. So do not switch many devices on for the first time all at once.",
            ]),
        ],
        "without": "The default list.",
        "keys": [
            ("add", "list of texts", "App IDs or <code>.flatpakref</code> addresses added to the default list.", "none"),
            ("remove", "list of texts", "Entries removed from the default list.", "none"),
            ("apps", "list of texts", "The whole list instead of the default. Does not work together with <code>add</code> or <code>remove</code>.", "the default list"),
        ],
    },
    "de": {
        "title": "Apps hinzufügen, entfernen oder ersetzen",
        "lead": "Welche Apps die Geräte installieren: mehr, weniger oder eine eigene Liste.",
        "purpose": [
            "Jedes Gerät installiert beim ersten Start die <a href=\"#default\">Standardliste der Apps</a> weiter unten. <code>apps.json</code> ändert diese Liste für die Geräte dieses Sticks, auf eine von zwei Arten:",
            "<strong>Die Standardliste behalten und ändern:</strong> <code>add</code> nennt Apps, die dazukommen. <code>remove</code> nennt Apps der Standardliste, die wegfallen. Der Rest folgt der Standardliste, auch wenn eine spätere Version von Goldfish OS sie ändert.",
            "<strong>Die ganze Liste selbst schreiben:</strong> <code>apps</code> ist die vollständige Liste. Die Geräte installieren genau diese Apps. Als Vorlage die Standardliste unten kopieren und ändern.",
        ],
        "default_head": "Die Standardliste",
        "default_intro": "Ohne <code>apps.json</code> installiert jedes Gerät diese Apps. Um eine wegzulassen, ihre ID unter <code>remove</code> eintragen, zum Beispiel für Secrets: <code>\"remove\": [\"org.gnome.World.Secrets\"]</code>.",
        "default_copy": "Dieselbe Liste als vollständige <code>apps.json</code> mit <code>apps</code>, zum Kopieren und Anpassen:",
        "default_name": "App", "default_id": "ID",
        "sections": [
            ("Flatpak und Flathub", [
                "Die Apps sind <strong>Flatpaks</strong>. Ein Flatpak läuft auf jedem Linux gleich und ist vom übrigen System getrennt. Die meisten Flatpaks kommen von <a href=\"https://flathub.org\"><strong>Flathub</strong></a>, dem zentralen App-Store für Linux. Flathub hat über 3.000 kostenlose Apps, von Schulsoftware über Grafik und Musik bis zum Programmieren. Goldfish OS kann jede App von Flathub installieren.",
            ]),
            ("Eine App und ihre ID finden", [
                "Die App auf <a href=\"https://flathub.org\">flathub.org</a> suchen und ihre Seite öffnen. Die <strong>App-ID</strong> ist der letzte Teil der Adresse. Die Seite des GNOME-Taschenrechners hat die Adresse <code>flathub.org/apps/org.gnome.Calculator</code>. Seine ID ist <code>org.gnome.Calculator</code>. Die ID genau übernehmen, mit Groß- und Kleinschreibung.",
            ]),
            ("Apps außerhalb von Flathub", [
                "Manche Apps gibt es nur anderswo, als <code>.flatpakref</code>-Datei. Dann statt einer ID die <code>https://</code>-Adresse dieser Datei in die Liste schreiben, zum Beispiel <code>https://dl.flatpark.org/app.concat.editor.flatpakref</code>. So ist Concat vorinstalliert.",
            ]),
            ("Gut zu wissen", [
                "Das Gerät deinstalliert Apps, die nicht mehr in der Liste stehen. Der Installer prüft, ob Flathub und jede <code>.flatpakref</code>-Adresse erreichbar sind, bevor er etwas löscht. Das Gerät lädt die Apps beim ersten Start herunter, bei der Standardliste etwa 2,5 GB. Viele Geräte deshalb nicht alle gleichzeitig zum ersten Mal einschalten.",
            ]),
        ],
        "without": "Die Standardliste.",
        "keys": [
            ("add", "Liste von Texten", "App-IDs oder <code>.flatpakref</code>-Adressen, die zur Standardliste kommen.", "keine"),
            ("remove", "Liste von Texten", "Einträge, die aus der Standardliste entfernt werden.", "keine"),
            ("apps", "Liste von Texten", "Die ganze Liste statt der Standardliste. Geht nicht zusammen mit <code>add</code> oder <code>remove</code>.", "die Standardliste"),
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
        "title": "Bookmarks, wallpaper, pointer speeds, layout, appearance",
        "lead": "Firefox bookmarks, the desktop background, the speed of mouse and touchpad, the layout of the desktop and the appearance of the shared account.",
        "purpose": [
            "The bookmarks are in the bookmarks toolbar of Firefox in the shared account. The wallpaper is a JPEG or PNG picture. It is on the stick next to <code>desktop.json</code>. The pointer speeds apply from the next login.",
            "The layout is the taskbar (taskbar with start menu at the bottom, window buttons on the right) or the dock (bar at the top, dock at the bottom, window buttons on the left). It applies from the next start.",
            "<code>appearance</code> is the device's default for style, accent colour and wallpaper, the same choices as the window <em>Darstellung</em>. A person with a personal drive can choose their own there; after <em>Abmelden</em> the device's default applies again. The wallpaper is one of the selection in the image (<code>config/wallpapers/</code>); a picture of its own (<code>wallpaper</code>) wins over it.",
        ],
        "without": "No bookmarks (the bookmarks toolbar stays hidden), the system's wallpaper, the pointer speeds of the school's <code>school.env</code>, the taskbar, the light style with the accent colour blue.",
        "keys": [
            ("account_name", "text", "The name of the shared account on the login screen, for example <code>\"School\"</code> or <code>\"Library\"</code>: 1 to 40 characters without <code>:</code>, <code>,</code> and <code>&amp;</code>. It applies from the next start.", "<em>Guest</em>, on a German system <em>Gast</em>"),
            ("bookmarks", "list of <code>{\"title\", \"url\"}</code>", "Bookmarks in the Firefox toolbar. <code>url</code> starts with <code>http://</code> or <code>https://</code>.", "none"),
            ("wallpaper", "text", "File name of a JPEG or PNG picture next to <code>desktop.json</code>, at most 20 MB.", "the system's wallpaper"),
            ("pointer.touchpad_speed", "number", "-1.0 (slow) to 1.0 (fast).", "<code>TOUCHPAD_SPEED</code> of <code>school.env</code>"),
            ("pointer.mouse_speed", "number", "-1.0 to 1.0.", "<code>MOUSE_SPEED</code> of <code>school.env</code>"),
            ("layout", "text", "<code>\"taskbar\"</code> or <code>\"dock\"</code>.", "<code>\"taskbar\"</code>"),
            ("appearance.style", "text", "<code>\"light\"</code> or <code>\"dark\"</code>.", "<code>\"light\"</code>"),
            ("appearance.accent", "text", "<code>\"blue\"</code>, <code>\"teal\"</code>, <code>\"green\"</code>, <code>\"yellow\"</code>, <code>\"orange\"</code>, <code>\"red\"</code>, <code>\"pink\"</code>, <code>\"purple\"</code> or <code>\"slate\"</code>.", "<code>\"blue\"</code>"),
            ("appearance.wallpaper", "text", "Name of a picture of the selection: its file name in <code>config/wallpapers/</code> without <code>.jpg</code>, for example <code>\"beach\"</code>.", "the system's wallpaper"),
            ("daily_restart", "text", "<code>\"on\"</code> restarts a device that was used and stayed on or asleep over night as soon as nobody uses it. It is tidy again then, and files saved only on the device are gone. A device can have its own setting in <a href=\"../device/\"><code>device.json</code></a>. The school server itself follows only its own. The switch <em>Restart devices for a new day</em> on the page <em>Server</em> of the school server's Device setup does the same.", "<code>\"off\"</code>"),
            ("keep_files", "object", "<code>keep</code>: <code>\"on\"</code> keeps files somebody saved only in the shared account after it signed out or the device restarted. Only the main password opens them: in the account <code>admin</code> in <em>Files</em>, entry <em>Kept files</em>, by the device and the time of the session. Browser data and hidden files are not kept. <code>session_mb</code> (default 500): a session with more megabytes is not kept at all. <code>days</code> (default 14): then they are deleted. <code>disk_percent</code> (default 10): what all sessions together may use of the disk, the oldest goes first. The note in <em>Downloads</em> then says that files are kept.", "<code>{\"keep\": \"off\"}</code>"),
        ],
    },
    "de": {
        "title": "Lesezeichen, Hintergrundbild, Zeigergeschwindigkeit, Anordnung, Darstellung",
        "lead": "Firefox-Lesezeichen, das Hintergrundbild, die Geschwindigkeit von Maus und Touchpad, die Anordnung des Desktops und die Darstellung des gemeinsamen Kontos.",
        "purpose": [
            "Die Lesezeichen stehen in der Lesezeichenleiste von Firefox im gemeinsamen Konto. Das Hintergrundbild ist ein JPEG- oder PNG-Bild. Es liegt auf dem Stick neben <code>desktop.json</code>. Die Zeigergeschwindigkeiten gelten ab der nächsten Anmeldung.",
            "Die Anordnung ist die Taskleiste (Taskleiste mit Startmenü unten, Fensterknöpfe rechts) oder das Dock (Leiste oben, Dock unten, Fensterknöpfe links). Sie gilt ab dem nächsten Start.",
            "<code>appearance</code> ist die Voreinstellung des Geräts für Stil, Akzentfarbe und Hintergrundbild, dieselbe Auswahl wie im Fenster <em>Darstellung</em>. Wer mit einem persönlichen Laufwerk angemeldet ist, kann dort eine eigene wählen; nach <em>Abmelden</em> gilt wieder die des Geräts. Das Hintergrundbild ist eines der Auswahl im Image (<code>config/wallpapers/</code>); ein eigenes Bild (<code>wallpaper</code>) hat Vorrang.",
        ],
        "without": "Keine Lesezeichen (die Lesezeichenleiste bleibt verborgen), das Hintergrundbild des Systems, die Zeigergeschwindigkeiten aus der <code>school.env</code> der Schule, die Taskleiste, der helle Stil mit der Akzentfarbe Blau.",
        "keys": [
            ("account_name", "Text", "Der Name des gemeinsamen Kontos auf dem Anmeldebildschirm, zum Beispiel <code>\"Schule\"</code> oder <code>\"Bibliothek\"</code>: 1 bis 40 Zeichen ohne <code>:</code>, <code>,</code> und <code>&amp;</code>. Er gilt ab dem nächsten Start.", "<em>Gast</em>, auf einem System in einer anderen Sprache <em>Guest</em>"),
            ("bookmarks", "Liste von <code>{\"title\", \"url\"}</code>", "Lesezeichen in der Firefox-Leiste. <code>url</code> beginnt mit <code>http://</code> oder <code>https://</code>.", "keine"),
            ("wallpaper", "Text", "Dateiname eines JPEG- oder PNG-Bildes neben <code>desktop.json</code>, höchstens 20 MB.", "Hintergrundbild des Systems"),
            ("pointer.touchpad_speed", "Zahl", "-1.0 (langsam) bis 1.0 (schnell).", "<code>TOUCHPAD_SPEED</code> aus <code>school.env</code>"),
            ("pointer.mouse_speed", "Zahl", "-1.0 bis 1.0.", "<code>MOUSE_SPEED</code> aus <code>school.env</code>"),
            ("layout", "Text", "<code>\"taskbar\"</code> (Taskleiste) oder <code>\"dock\"</code> (Dock).", "<code>\"taskbar\"</code>"),
            ("appearance.style", "Text", "<code>\"light\"</code> (Hell) oder <code>\"dark\"</code> (Dunkel).", "<code>\"light\"</code>"),
            ("appearance.accent", "Text", "<code>\"blue\"</code>, <code>\"teal\"</code>, <code>\"green\"</code>, <code>\"yellow\"</code>, <code>\"orange\"</code>, <code>\"red\"</code>, <code>\"pink\"</code>, <code>\"purple\"</code> oder <code>\"slate\"</code>.", "<code>\"blue\"</code>"),
            ("appearance.wallpaper", "Text", "Name eines Bildes der Auswahl: sein Dateiname in <code>config/wallpapers/</code> ohne <code>.jpg</code>, zum Beispiel <code>\"beach\"</code>.", "Hintergrundbild des Systems"),
            ("daily_restart", "Text", "<code>\"on\"</code> (ein) startet ein Gerät neu, das nach der Benutzung über Nacht an oder im Ruhezustand blieb, sobald es niemand benutzt. Dann ist es wieder aufgeräumt, und nur auf dem Gerät gespeicherte Dateien sind weg. Ein Gerät kann in seiner <a href=\"../device/\"><code>device.json</code></a> eine eigene Einstellung haben. Der Schulserver selbst folgt nur seiner eigenen. Dasselbe bewirkt der Schalter <em>Geräte für einen neuen Tag neu starten</em> auf der Seite <em>Server</em> in der Geräte-Einrichtung des Schulservers.", "<code>\"off\"</code>"),
            ("keep_files", "Objekt", "<code>keep</code>: <code>\"on\"</code> (ein) hebt Dateien, die jemand nur im gemeinsamen Konto gespeichert hat, nach dem Abmelden oder einem Neustart auf. Öffnen lassen sie sich nur mit dem Hauptpasswort: im Konto <code>admin</code> in <em>Dateien</em> unter <em>Aufgehobene Dateien</em>, nach Gerät und Uhrzeit der Sitzung. Browserdaten und versteckte Dateien werden nicht aufgehoben. <code>session_mb</code> (sonst 500): Von einer Sitzung mit mehr Megabyte wird nichts aufgehoben. <code>days</code> (sonst 14): Danach werden sie gelöscht. <code>disk_percent</code> (sonst 10): So viel Prozent der Festplatte dürfen alle Sitzungen zusammen belegen, die älteste fällt zuerst weg. Der Hinweis in <em>Downloads</em> sagt dann, dass Dateien aufgehoben werden.", "<code>{\"keep\": \"off\"}</code>"),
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
            "The installer shows the rooms of <code>rooms.json</code> above the room question. The room is still typed. A device in a room of the list gets that room's printers. The first one is its default printer. A device in any other room gets the printers of <code>default_printers</code>. A printer can belong to several rooms.",
            "<strong>If the file lists printers, the devices no longer search the network for printers.</strong> That also holds in a room without printers. If the file lists no printer, every printer that announces itself in the network appears.",
        ],
        "sections": [
            ("The printer's address", [
                "Every printer must support driverless printing (IPP Everywhere, AirPrint or Mopria). Nearly every network printer since about 2015 does.",
                "<strong>The printer has a fixed IP address:</strong> <code>ipp://192.168.10.25/ipp/print</code>.",
                "<strong>The printer has no fixed IP address:</strong> then use its Bonjour name. The printer announces itself in the network with this name. It is on the network status page, which you print from the printer's menu. Add <code>.local</code> to the name. <code>hp-lehrerzimmer</code> becomes <code>ipp://hp-lehrerzimmer.local/ipp/print</code>. Bonjour names only work when the printer and the devices are in the same network segment.",
                "In the <a href=\"#editor\">editor on this page</a> type only the IP address or the Bonjour name. The editor builds the address.",
            ]),
        ],
        "without": "The room is typed during the installation. The devices find printers in the network by themselves.",
        "keys": [
            ("rooms[].name", "text", "The room as in the device name: letters a-z and digits. Every name only once.", "required"),
            ("rooms[].printers", "list of printer names", "The room's printers. The first is the default printer. Each must be in <code>printers</code>.", "no printer"),
            ("printers[].name", "text", "Queue name: letters, digits, <code>-</code>, <code>_</code>, <code>.</code>, no spaces. Every name only once.", "required"),
            ("printers[].uri", "text", "<code>ipp://</code> or <code>ipps://</code> address of the printer, with its IP address or its <code>.local</code> name.", "required"),
            ("printers[].description", "text", "Name shown in print dialogs.", "the queue name"),
            ("printers[].location", "text", "Location shown in print dialogs.", "empty"),
            ("default_printers", "list of printer names", "The printers of a device whose room is not in <code>rooms</code>.", "no printer"),
            ("only_released_printers", "true or false", "<code>true</code>: only the printers of this file are used, also while it lists none. Then no printer of the network appears, not even in print dialogs. That keeps out a laptop that pretends to be a printer. The switch <em>Only released printers</em> (Nur freigegebene Drucker) on the page <em>Rooms</em> of the school server's Device setup does the same; there you also search for printers and assign them to rooms.", "<code>false</code>"),
        ],
        "extra_keys": "Other keys in a room are ignored, so that later versions can add to a room.",
    },
    "de": {
        "title": "Räume und ihre Drucker",
        "lead": "Die Räume der Schule, im Installer angezeigt, und die Drucker jedes Raums.",
        "purpose": [
            "Der Installer zeigt die Räume aus <code>rooms.json</code> über der Frage nach dem Raum. Der Raum wird trotzdem eingetippt. Ein Gerät in einem Raum der Liste bekommt die Drucker dieses Raums. Der erste ist sein Standarddrucker. Ein Gerät in einem anderen Raum bekommt die Drucker aus <code>default_printers</code>. Ein Drucker kann zu mehreren Räumen gehören.",
            "<strong>Nennt die Datei Drucker, suchen die Geräte nicht mehr im Netzwerk nach Druckern.</strong> Das gilt auch in einem Raum ohne Drucker. Nennt die Datei keinen Drucker, erscheint jeder Drucker, der sich im Netzwerk meldet.",
        ],
        "sections": [
            ("Die Adresse des Druckers", [
                "Jeder Drucker muss ohne Treiber drucken können (IPP Everywhere, AirPrint oder Mopria). Das kann fast jeder Netzwerkdrucker seit etwa 2015.",
                "<strong>Der Drucker hat eine feste IP-Adresse:</strong> <code>ipp://192.168.10.25/ipp/print</code>.",
                "<strong>Der Drucker hat keine feste IP-Adresse:</strong> Dann seinen Bonjour-Namen verwenden. Mit diesem Namen meldet sich der Drucker im Netzwerk. Er steht auf der Netzwerk-Statusseite, die sich über das Menü des Druckers ausdrucken lässt. An den Namen <code>.local</code> anhängen. Aus <code>hp-lehrerzimmer</code> wird <code>ipp://hp-lehrerzimmer.local/ipp/print</code>. Bonjour-Namen funktionieren nur, wenn Drucker und Geräte im selben Netzwerksegment sind.",
                "Im <a href=\"#editor\">Editor auf dieser Seite</a> nur die IP-Adresse oder den Bonjour-Namen eintippen. Der Editor setzt die Adresse zusammen.",
            ]),
        ],
        "without": "Der Raum wird bei der Installation eingetippt. Die Geräte finden Drucker im Netzwerk von selbst.",
        "keys": [
            ("rooms[].name", "Text", "Der Raum wie im Gerätenamen: Buchstaben a-z und Ziffern. Jeder Name nur einmal.", "Pflicht"),
            ("rooms[].printers", "Liste von Druckernamen", "Die Drucker des Raums. Der erste ist der Standarddrucker. Jeder muss in <code>printers</code> stehen.", "kein Drucker"),
            ("printers[].name", "Text", "Name der Warteschlange: Buchstaben, Ziffern, <code>-</code>, <code>_</code>, <code>.</code>, keine Leerzeichen. Jeder Name nur einmal.", "Pflicht"),
            ("printers[].uri", "Text", "<code>ipp://</code>- oder <code>ipps://</code>-Adresse des Druckers, mit seiner IP-Adresse oder seinem <code>.local</code>-Namen.", "Pflicht"),
            ("printers[].description", "Text", "Name in den Druckdialogen.", "der Name der Warteschlange"),
            ("printers[].location", "Text", "Standort in den Druckdialogen.", "leer"),
            ("default_printers", "Liste von Druckernamen", "Die Drucker eines Geräts, dessen Raum nicht in <code>rooms</code> steht.", "kein Drucker"),
            ("only_released_printers", "true oder false", "<code>true</code>: Nur die Drucker dieser Datei gelten, auch wenn sie noch keinen nennt. Dann erscheint kein Drucker aus dem Netz, auch nicht in Druckdialogen. So bleibt ein Laptop außen vor, der sich als Drucker ausgibt. Dasselbe bewirkt der Schalter <em>Nur freigegebene Drucker</em> auf der Seite <em>Räume</em> in der Geräte-Einrichtung des Schulservers. Dort lassen sich Drucker auch suchen und Räumen zuordnen.", "<code>false</code>"),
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
        "title": "Network drives for \u201cMy files\u201d",
        "lead": "The drives of a file server or a school cloud, after a sign-in at the start of the session.",
        "purpose": [
            "With this file the window <strong>My files</strong> opens at the start of the session. Pupils and teachers type their username and password and click <em>Sign in</em>. After that the drives are in <em>Files</em> and in the file dialogs of the apps, each once under its name, with an eject button that disconnects it. Marmota Office saves to them directly. The drives stay until a click on <em>Sign out</em> next to the clock or until the device restarts. <em>Continue without signing in</em> closes the window. The password is never saved.",
            "The file lists the services under <code>services</code>, for example a file server or a cloud. Each service has a name and its drives.",
        ],
        "sections": [
            ("Typical cases", [
                "<strong>Windows file server (SMB).</strong> <code>smb://server.school.example/{user}$</code> is the home share of each person. <code>{user}</code> is replaced by the username typed in. <code>smb://server.school.example/shared</code> is a share for all. Put the Windows domain in <code>domain</code>.",
                "<strong>The <code>$</code> at the end</strong> belongs to the share's name. On a Windows file server a share whose name ends with <code>$</code> is hidden. It does not show in the server's list but opens by its exact name. Home folders are often shared this way under the username. When anna.muster signs in, <code>smb://server.school.example/{user}$</code> becomes <code>smb://server.school.example/anna.muster$</code>. If all home folders are in one hidden share, for example <code>home$</code>, the address is <code>smb://server.school.example/home$/{user}</code>.",
                "<strong>LernSax.</strong> <code>davs://www.lernsax.de/webdav.php</code>. The username is the LernSax e-mail address. Deleting over WebDAV is off in LernSax by default. It can be allowed in the settings of each file storage.",
                "<strong>Nextcloud.</strong> <code>davs://cloud.example.org/remote.php/dav/files/{user}/</code>. Accounts with two-factor authentication need an app password (Nextcloud: <em>Settings, Security, Devices &amp; sessions</em>).",
                "<strong>Personal drive.</strong> Mark the home drive with <code>\"personal\": true</code>. Then the menu next to the clock offers <em>Darstellung</em> after the sign-in. The person's style, accent colour, wallpaper and pointer speeds are saved in the file <code>.goldfish.json</code> on that drive and follow them to every device.",
                "<code>davs://</code> is encrypted. <code>dav://</code> is not and belongs only inside the school's network.",
            ]),
        ],
        "without": "No network drives. The window does not open.",
        "keys": [
            ("services[].name", "text", "The service's name in the window.", "required"),
            ("services[].domain", "text", "Windows domain for the sign-in (letters, digits, <code>.</code>, <code>-</code>).", "none"),
            ("services[].drives[].name", "text", "The drive's name, also in <em>Files</em>. <code>{user}</code> is replaced by the username given at sign-in, for example <code>{ \"name\": \"{user}\", \"url\": \"smb://server.school.example/{user}$\" }</code>.", "required"),
            ("services[].drives[].url", "text", "<code>smb://</code>, <code>dav://</code> or <code>davs://</code> address. <code>{user}</code> is replaced by the username given at sign-in. The server's name is read in lower case.", "required"),
            ("services[].drives[].personal", "<code>true</code> or <code>false</code>", "<code>true</code> marks the person's own drive. It keeps their <em>Darstellung</em> in the file <code>.goldfish.json</code>. At most one drive. The school server's own folder is marked by itself.", "<code>false</code>"),
        ],
    },
    "de": {
        "title": "Netzlaufwerke für \u201eMeine Dateien\u201c",
        "lead": "Die Laufwerke eines Dateiservers oder einer Schul-Cloud, nach einer Anmeldung zu Beginn der Sitzung.",
        "purpose": [
            "Mit dieser Datei öffnet sich zu Beginn der Sitzung das Fenster <strong>Meine Dateien</strong>. Schüler:innen und Lehrer:innen geben Benutzername und Passwort ein und klicken auf <em>Anmelden</em>. Danach stehen die Laufwerke in <em>Dateien</em> und in den Dateidialogen der Apps, jedes einmal unter seinem Namen, mit einem Auswerfen-Knopf, der es trennt. Marmota Office speichert direkt darauf. Die Laufwerke bleiben bis zum Klick auf <em>Abmelden</em> neben der Uhr oder bis zum Neustart des Geräts. <em>Ohne Anmeldung weiter</em> schließt das Fenster. Das Passwort wird nie gespeichert.",
            "Die Datei nennt unter <code>services</code> die Dienste, zum Beispiel einen Dateiserver oder eine Cloud. Jeder Dienst hat einen Namen und seine Laufwerke.",
        ],
        "sections": [
            ("Typische Fälle", [
                "<strong>Windows-Dateiserver (SMB).</strong> <code>smb://server.schule.example/{user}$</code> ist das Home-Laufwerk jeder Person. <code>{user}</code> wird durch den eingegebenen Benutzernamen ersetzt. <code>smb://server.schule.example/tausch</code> ist eine Freigabe für alle. Die Windows-Domäne gehört in <code>domain</code>.",
                "<strong>Das <code>$</code> am Ende</strong> gehört zum Namen der Freigabe. Auf einem Windows-Dateiserver ist eine Freigabe mit <code>$</code> am Ende versteckt. Sie erscheint nicht in der Liste des Servers, öffnet sich aber über ihren genauen Namen. Home-Laufwerke sind oft so unter dem Benutzernamen freigegeben. Meldet sich anna.muster an, wird aus <code>smb://server.schule.example/{user}$</code> die Adresse <code>smb://server.schule.example/anna.muster$</code>. Liegen alle Home-Laufwerke in einer versteckten Freigabe, zum Beispiel <code>home$</code>, lautet die Adresse <code>smb://server.schule.example/home$/{user}</code>.",
                "<strong>LernSax.</strong> <code>davs://www.lernsax.de/webdav.php</code>. Der Benutzername ist die LernSax-E-Mail-Adresse. Löschen über WebDAV ist in LernSax zunächst ausgeschaltet. Es lässt sich in den Einstellungen jeder Dateiablage erlauben.",
                "<strong>Nextcloud.</strong> <code>davs://cloud.example.org/remote.php/dav/files/{user}/</code>. Konten mit Zwei-Faktor-Anmeldung brauchen ein App-Passwort (Nextcloud: <em>Einstellungen, Sicherheit, Geräte &amp; Sitzungen</em>).",
                "<strong>Persönliches Laufwerk.</strong> Das eigene Laufwerk mit <code>\"personal\": true</code> markieren. Dann bietet das Menü neben der Uhr nach der Anmeldung <em>Darstellung</em> an. Stil, Akzentfarbe, Hintergrundbild und Zeigergeschwindigkeit der Person liegen in der Datei <code>.goldfish.json</code> auf diesem Laufwerk und folgen ihr auf jedes Gerät.",
                "<code>davs://</code> ist verschlüsselt. <code>dav://</code> ist es nicht und gehört nur ins Netzwerk der Schule.",
            ]),
        ],
        "without": "Keine Netzlaufwerke. Das Fenster öffnet sich nicht.",
        "keys": [
            ("services[].name", "Text", "Name des Dienstes im Fenster.", "Pflicht"),
            ("services[].domain", "Text", "Windows-Domäne für die Anmeldung (Buchstaben, Ziffern, <code>.</code>, <code>-</code>).", "keine"),
            ("services[].drives[].name", "Text", "Name des Laufwerks, auch in <em>Dateien</em>. <code>{user}</code> wird durch den Benutzernamen der Anmeldung ersetzt, zum Beispiel <code>{ \"name\": \"{user}\", \"url\": \"smb://server.schule.example/{user}$\" }</code>.", "Pflicht"),
            ("services[].drives[].url", "Text", "<code>smb://</code>-, <code>dav://</code>- oder <code>davs://</code>-Adresse. <code>{user}</code> wird durch den Benutzernamen der Anmeldung ersetzt. Der Servername wird klein geschrieben gelesen.", "Pflicht"),
            ("services[].drives[].personal", "<code>true</code> oder <code>false</code>", "<code>true</code> markiert das eigene Laufwerk der Person. Dort liegt ihre <em>Darstellung</em> in der Datei <code>.goldfish.json</code>. Höchstens ein Laufwerk. Den eigenen Ordner des Schulservers markiert er selbst.", "<code>false</code>"),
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
        "lead": "Turns the classroom management on. The app Classroom shows, locks and controls the screens of a room, switches the devices on and off and blocks internet, network drives, USB sticks and media devices.",
        "purpose": [
            "With the app <strong>Classroom</strong> teachers see the screens of the devices in the room. They lock screens, block internet, network drives, USB sticks and media devices, control one device, switch devices on and off and see the signs the pupils raise. The page <a href=\"../../classroom/\">Classroom management</a> shows what the app does and how to set it up. <code>classroom.json</code> turns the app on. The file holds the <strong>school key</strong>. <strong>The whole school has one key</strong>, the same on every device.",
            "<strong>Generate the key once.</strong> Click <strong>Generate key</strong> in the <a href=\"#editor\">editor on this page</a> and download <code>classroom.json</code>. Put the same file on every installer stick of the school and store it nowhere else. Do not generate a new key for every stick. Devices with different keys do not reach each other.",
            "<strong>The file is secret.</strong> Whoever has it can view, control, lock and switch off every device of the school and block its internet. Keep the stick in a safe place. A pupils' device stores the key encrypted with the admin password. Only the teacher PC and the school server hold it ready to use, readable by root only.",
        ],
        "sections": [
            ("Getting the key onto the devices", [
                "<strong>At installation:</strong> with <code>classroom.json</code> on the stick, every device installed from this stick has the key.",
                "<strong>Devices that are already installed:</strong> sign in as <code>admin</code> and open <strong>Device setup</strong>. Plug in the stick and click <strong>Apply</strong> on the page <strong>USB stick</strong>. The device applies only the files on the stick. Everything else stays. A stick with only <code>classroom.json</code> is enough. The device then encrypts the key as soon as somebody opens <em>Classroom</em> with the admin password there.",
                "<strong>Changing the admin password:</strong> Device setup asks for the password until now and encrypts the key anew. If it is forgotten, apply <code>classroom.json</code> from the stick once more.",
                "<strong>Checking it:</strong> Device setup shows the key's fingerprint on the page <em>Device</em> under <em>School key</em>. The editor shows the same fingerprint under the key. On a device without the file it says <em>Not set up</em>.",
                "<strong>A new key</strong>, for example after a stick was lost: generate the key, put it on the sticks and apply it on every device. The app of a device with the new key does not reach a device with the old key.",
            ]),
            ("The teacher PC and who may open the app", [
                "A device becomes the <strong>teacher PC</strong> of its room when the switch <strong>Teacher PC</strong> is on, on the page <em>Device</em> of Device setup. Then click <em>Apply</em>. <code>\"role\": \"teacher\"</code> in <a href=\"../device/\"><code>device.json</code></a> on a stick for that one device does the same. On the teacher PC the app <em>Classroom</em> opens <strong>without a password</strong>. The teacher PC itself has no tile.",
                "On <strong>every other device</strong> with the school key the app asks for the <strong>admin password</strong> every time. The device does not remember it. A device without <code>classroom.json</code> has no app <em>Classroom</em>, does not announce itself in the network and cannot be reached.",
            ]),
            ("With a school server", [
                "A <a href=\"../server/\">school server</a> changes nothing of the above. Every device keeps the school key. The teacher PC and the admin password work as before, also while the school server is off. The school server hands the key out encrypted only. Put <code>classroom.json</code> on the school server too. It comes from the stick at installation or later by the page <em>USB stick</em> of its <em>Device setup</em>.",
                "With a school server there is one more way. When a <strong>teacher</strong> signs in to <em>My files</em> on a device of the school, <em>Classroom</em> opens on that device without the admin password. This lasts until sign-out, at most until midnight. Pupils can never open the app.",
                "On the school server the page <em>Devices</em> of the app <em>School server</em> has the commands <em>Switch on</em>, <em>Restart</em>, <em>Switch off</em> and <em>Load update now</em>. Before a restart and before switching off the device shows a notice for 60 seconds. The commands also work for teacher PCs. Teacher PCs accept no other commands.",
            ]),
        ],
        "without": "No classroom management. The device has no app Classroom, does not announce itself in the network, cannot be viewed, controlled, locked or switched and shows no indicator.",
        "keys": [
            ("private_key", "text", "The school key: an Ed25519 private key in OpenSSH's format without a passphrase, the text from <code>-----BEGIN OPENSSH PRIVATE KEY-----</code> to <code>-----END OPENSSH PRIVATE KEY-----</code> with <code>\\n</code> for the line ends. <strong>Generate key</strong> in the editor writes it. The example value <code>generate-me</code> is refused.", "required"),
        ],
    },
    "de": {
        "title": "Schulschlüssel der Klassenraum-Verwaltung",
        "lead": "Schaltet die Klassenraum-Verwaltung ein. Die App Klassenraum zeigt, sperrt und steuert die Bildschirme eines Raums, schaltet die Geräte ein und aus und sperrt Internet, Netzlaufwerke, USB-Sticks und Mediengeräte.",
        "purpose": [
            "Mit der App <strong>Klassenraum</strong> sehen Lehrer:innen die Bildschirme der Geräte im Raum. Sie sperren Bildschirme, Internet, Netzlaufwerke, USB-Sticks und Mediengeräte, steuern ein Gerät, schalten Geräte ein und aus und sehen die Meldungen der Schüler:innen. Die Seite <a href=\"../../classroom/\">Klassenraum</a> zeigt, was die App kann und wie sie eingerichtet wird. <code>classroom.json</code> schaltet die App ein. Die Datei enthält den <strong>Schulschlüssel</strong>. <strong>Die ganze Schule hat einen Schlüssel</strong>, auf jedem Gerät denselben.",
            "<strong>Den Schlüssel einmal erzeugen.</strong> Im <a href=\"#editor\">Editor auf dieser Seite</a> auf <strong>Schlüssel erzeugen</strong> klicken und <code>classroom.json</code> herunterladen. Dieselbe Datei auf jeden Installations-Stick der Schule legen und nirgends sonst ablegen. Nicht für jeden Stick einen neuen Schlüssel erzeugen. Geräte mit verschiedenen Schlüsseln erreichen einander nicht.",
            "<strong>Die Datei ist geheim.</strong> Wer sie hat, kann jedes Gerät der Schule ansehen, steuern, sperren und ausschalten und sein Internet sperren. Den Stick sicher aufbewahren. Ein Gerät der Schüler:innen speichert den Schlüssel mit dem Admin-Passwort verschlüsselt. Nur Lehrerrechner und Schulserver haben ihn benutzbar gespeichert, lesbar nur für root.",
        ],
        "sections": [
            ("Den Schlüssel auf die Geräte bringen", [
                "<strong>Bei der Installation:</strong> Liegt <code>classroom.json</code> auf dem Stick, hat jedes Gerät den Schlüssel, das von diesem Stick installiert wird.",
                "<strong>Schon installierte Geräte:</strong> Als <code>admin</code> anmelden und die <strong>Geräte-Einrichtung</strong> öffnen. Den Stick einstecken und auf der Seite <strong>USB-Stick</strong> auf <strong>Übernehmen</strong> klicken. Das Gerät übernimmt nur die Dateien auf dem Stick. Alles andere bleibt. Ein Stick mit nur <code>classroom.json</code> genügt. Das Gerät verschlüsselt den Schlüssel dann, sobald dort jemand <em>Klassenraum</em> mit dem Admin-Passwort öffnet.",
                "<strong>Das Admin-Passwort ändern:</strong> Die Geräte-Einrichtung fragt nach dem bisherigen Passwort und verschlüsselt den Schlüssel neu. Ist es vergessen, <code>classroom.json</code> noch einmal vom Stick übernehmen.",
                "<strong>Prüfen:</strong> Die Geräte-Einrichtung zeigt auf der Seite <em>Gerät</em> unter <em>Schulschlüssel</em> den Fingerabdruck des Schlüssels. Der Editor zeigt denselben Fingerabdruck unter dem Schlüssel. Auf einem Gerät ohne die Datei steht dort <em>Nicht eingerichtet</em>.",
                "<strong>Ein neuer Schlüssel</strong>, zum Beispiel nach einem verlorenen Stick: Den Schlüssel erzeugen, auf die Sticks legen und auf jedem Gerät übernehmen. Die App eines Geräts mit dem neuen Schlüssel erreicht ein Gerät mit dem alten Schlüssel nicht.",
            ]),
            ("Der Lehrerrechner und wer die App öffnen darf", [
                "Ein Gerät wird zum <strong>Lehrerrechner</strong> seines Raums, wenn in der Geräte-Einrichtung auf der Seite <em>Gerät</em> der Schalter <strong>Lehrerrechner</strong> eingeschaltet ist. Danach auf <em>Übernehmen</em> klicken. Dasselbe bewirkt <code>\"role\": \"teacher\"</code> in <a href=\"../device/\"><code>device.json</code></a> auf einem Stick für dieses eine Gerät. Auf dem Lehrerrechner öffnet sich die App <em>Klassenraum</em> <strong>ohne Passwort</strong>. Der Lehrerrechner selbst hat keine Kachel.",
                "Auf <strong>jedem anderen Gerät</strong> mit dem Schulschlüssel fragt die App jedes Mal nach dem <strong>Admin-Passwort</strong>. Das Gerät merkt es sich nicht. Ein Gerät ohne <code>classroom.json</code> hat keine App <em>Klassenraum</em>, meldet sich nicht im Netzwerk und ist nicht erreichbar.",
            ]),
            ("Mit einem Schulserver", [
                "Ein <a href=\"../server/\">Schulserver</a> ändert daran nichts. Jedes Gerät behält den Schulschlüssel. Lehrerrechner und Admin-Passwort funktionieren wie bisher, auch wenn der Schulserver ausgeschaltet ist. Der Schulserver verteilt den Schlüssel nur verschlüsselt. <code>classroom.json</code> gehört auch auf den Schulserver. Sie kommt bei der Installation vom Stick oder später über die Seite <em>USB-Stick</em> seiner <em>Geräte-Einrichtung</em>.",
                "Mit Schulserver gibt es einen weiteren Weg. Meldet sich eine <strong>Lehrer:in</strong> auf einem Gerät der Schule in <em>Meine Dateien</em> an, öffnet sich <em>Klassenraum</em> auf diesem Gerät ohne Admin-Passwort. Das gilt bis zur Abmeldung, längstens bis Mitternacht. Schüler:innen können die App nie öffnen.",
                "Auf dem Schulserver hat die Seite <em>Geräte</em> der App <em>Schulserver</em> die Befehle <em>Einschalten</em>, <em>Neu starten</em>, <em>Ausschalten</em> und <em>Update jetzt laden</em>. Vor dem Neustart und vor dem Ausschalten zeigt das Gerät 60 Sekunden lang einen Hinweis. Die Befehle gelten auch für Lehrerrechner. Andere Befehle nehmen Lehrerrechner nicht an.",
            ]),
        ],
        "without": "Keine Klassenraum-Verwaltung. Das Gerät hat keine App Klassenraum, meldet sich nicht im Netzwerk, lässt sich nicht ansehen, steuern, sperren oder schalten und zeigt keine Anzeige.",
        "keys": [
            ("private_key", "Text", "Der Schulschlüssel: ein privater Ed25519-Schlüssel im Format von OpenSSH ohne Passphrase, der Text von <code>-----BEGIN OPENSSH PRIVATE KEY-----</code> bis <code>-----END OPENSSH PRIVATE KEY-----</code> mit <code>\\n</code> für die Zeilenenden. <strong>Schlüssel erzeugen</strong> im Editor schreibt ihn. Der Beispielwert <code>generate-me</code> wird abgelehnt.", "Pflicht"),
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
        "lead": "With the pairing key the devices of the school find the school server and pair with it by themselves. The file also names the device that becomes the school server.",
        "purpose": [
            "The <strong>school server</strong> is a Goldfish device with the role <em>School server</em>. The devices of the school report to it. Its app <strong>School server</strong> shows them on the page <em>Devices</em> and exports the list as CSV. <code>server.json</code> holds the <strong>pairing key</strong>. <strong>The whole school has one key</strong>, the same on every stick. Step by step with pictures: <a href=\"../../server/connect/\">Set up the school server and connect devices</a>.",
            "<strong>Generate the key once.</strong> Click <strong>Generate key</strong> in the <a href=\"#editor\">editor on this page</a>, or use <code>openssl rand -base64 32</code>. Put the same file on every installer stick of the school.",
            "<strong>The file is secret.</strong> Whoever has it can pair a device with the school server or pose as the school server. Keep the stick in a safe place. On the device only root can read the key. A device with a TPM 2.0 stores it encrypted. A removed disk then does not give it away. The school server never hands the file out.",
        ],
        "sections": [
            ("How the devices pair", [
                "The device that <code>server</code> names becomes the school server by itself. This happens at its first start and after <strong>Apply</strong> on the page <strong>USB stick</strong> of <strong>Device setup</strong>. Every other device with the key looks for the school server in the network and pairs with it. Both sides prove that they have the key, without sending it. If the device does not find the school server, it tries again at every start and every update check.",
                "Without <code>server</code> the school server is the device on which the switch <em>School server</em> is on in Device setup. The other devices pair with the one school server in the network that has the key. If two school servers have the key, a device pairs with neither. Device setup says so.",
                "<strong>Without <code>server.json</code>:</strong> sign in as <code>admin</code> and open <strong>Device setup</strong>. On the page <em>Server</em> click <strong>Connect</strong> next to the school server. The dialog shows a code. The same code is on the school server, on the page <em>Server</em> of Device setup. If it is the same, enter the school server's main password.",
                "The switch <em>School server</em> on the page <em>Server</em> of Device setup takes precedence over <code>server</code> for that one device.",
            ]),
        ],
        "without": "No pairing by key. A device pairs only by hand in Device setup, with the school server's main password. No device becomes the school server by itself.",
        "keys": [
            ("key", "text", "The pairing key: 32 random bytes in base64, 44 characters ending in <code>=</code>. <strong>Generate key</strong> in the editor writes it. The example value <code>generate-me</code> is refused.", "required"),
            ("server", "text", "The device name of the school server, room and number with a hyphen, for example <code>r12-01</code>. That device takes the role by itself.", "none"),
        ],
    },
    "de": {
        "title": "Verbindungsschlüssel des Schulservers",
        "lead": "Mit dem Verbindungsschlüssel finden die Geräte der Schule den Schulserver und verbinden sich von selbst mit ihm. Die Datei nennt auch das Gerät, das Schulserver wird.",
        "purpose": [
            "Der <strong>Schulserver</strong> ist ein Goldfish-Gerät mit der Rolle <em>Schulserver</em>. Die Geräte der Schule melden sich bei ihm. Seine App <strong>Schulserver</strong> zeigt sie auf der Seite <em>Geräte</em> und exportiert die Liste als CSV. <code>server.json</code> enthält den <strong>Verbindungsschlüssel</strong>. <strong>Die ganze Schule hat einen Schlüssel</strong>, auf jedem Stick denselben. Schritt für Schritt mit Bildern: <a href=\"../../server/connect/\">Schulserver einrichten und Geräte verbinden</a>.",
            "<strong>Den Schlüssel einmal erzeugen.</strong> Im <a href=\"#editor\">Editor auf dieser Seite</a> auf <strong>Schlüssel erzeugen</strong> klicken oder <code>openssl rand -base64 32</code> verwenden. Dieselbe Datei auf jeden Installations-Stick der Schule legen.",
            "<strong>Die Datei ist geheim.</strong> Wer sie hat, kann ein Gerät mit dem Schulserver verbinden oder sich als Schulserver ausgeben. Den Stick sicher aufbewahren. Auf dem Gerät kann nur root den Schlüssel lesen. Ein Gerät mit TPM 2.0 speichert ihn verschlüsselt. Eine ausgebaute Festplatte verrät ihn dann nicht. Der Schulserver gibt die Datei nie weiter.",
        ],
        "sections": [
            ("Wie sich die Geräte verbinden", [
                "Das Gerät, das <code>server</code> nennt, wird von selbst zum Schulserver. Das geschieht beim ersten Start und nach <strong>Übernehmen</strong> auf der Seite <strong>USB-Stick</strong> der <strong>Geräte-Einrichtung</strong>. Jedes andere Gerät mit dem Schlüssel sucht den Schulserver im Netzwerk und verbindet sich mit ihm. Beide Seiten weisen nach, dass sie den Schlüssel haben, ohne ihn zu senden. Findet das Gerät den Schulserver nicht, versucht es das bei jedem Start und jeder Updatesuche wieder.",
                "Ohne <code>server</code> ist der Schulserver das Gerät, auf dem in der Geräte-Einrichtung der Schalter <em>Schulserver</em> eingeschaltet ist. Die anderen Geräte verbinden sich mit dem einen Schulserver im Netzwerk, der den Schlüssel hat. Haben zwei Schulserver den Schlüssel, verbindet sich ein Gerät mit keinem. Die Geräte-Einrichtung meldet das.",
                "<strong>Ohne <code>server.json</code>:</strong> Als <code>admin</code> anmelden und die <strong>Geräte-Einrichtung</strong> öffnen. Auf der Seite <em>Server</em> neben dem Schulserver auf <strong>Verbinden</strong> klicken. Der Dialog zeigt einen Code. Derselbe Code steht auf dem Schulserver auf der Seite <em>Server</em> der Geräte-Einrichtung. Stimmt er, das Hauptpasswort des Schulservers eingeben.",
                "Der Schalter <em>Schulserver</em> auf der Seite <em>Server</em> der Geräte-Einrichtung hat für dieses eine Gerät Vorrang vor <code>server</code>.",
            ]),
        ],
        "without": "Kein Verbinden per Schlüssel. Ein Gerät verbindet sich nur von Hand in der Geräte-Einrichtung, mit dem Hauptpasswort des Schulservers. Kein Gerät wird von selbst zum Schulserver.",
        "keys": [
            ("key", "Text", "Der Verbindungsschlüssel: 32 Zufallsbytes in Base64, 44 Zeichen mit <code>=</code> am Ende. <strong>Schlüssel erzeugen</strong> im Editor schreibt ihn. Der Beispielwert <code>generate-me</code> wird abgelehnt.", "Pflicht"),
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
    "https://dl.flatpark.org/net.wi7.MarmotaOffice.flatpakref": ("Marmota Office", "Marmota Office"),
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
    "https://dl.flatpark.org/net.wi7.MarmotaOffice.flatpakref": "https://flatpark.org/apps/net.wi7.MarmotaOffice/",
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
            "The settings for the devices are small text files (JSON) on the stick's drive <strong>GOLDFISH</strong>, one per topic. <strong>Every file is optional.</strong> Without a file the default applies, or the feature stays off.",
            "The folder <code>examples</code> on every stick holds an example of each file. Copy the ones you need to the <strong>top level</strong> of the drive, next to <code>inventory.csv</code>. Then change them with Notepad, TextEdit or any other text editor.",
        ],
        "editor_head": "Easier: the editor on each page",
        "editor": "Each file's page has an editor. The form checks the file with the installer's rules and downloads it. Nothing leaves your computer. Every stick also holds <code>examples/config-editor.html</code>. That page edits all nine files and works without a network.",
        "files_head": "The files",
        "rules_head": "Rules for every file",
        "rules": [
            "Only files at the top level of the GOLDFISH drive count. The installer ignores other files and folders.",
            "Texts are in double quotes, <code>true</code>/<code>false</code> and numbers without quotes. A comma stands between entries, none after the last one. Comments do not work.",
            "Every file starts with <code>\"version\": 1</code>.",
            "The installer refuses unknown keys. So a typing error does not go unnoticed.",
            "The installer checks all files before it asks or erases anything. If a file cannot be used, it names the file, the line and the reason, and stops.",
        ],
        "later_head": "Changing the settings of installed devices",
        "later": [
            "Each device keeps its files, but not <code>admin.json</code> and not the Wi-Fi password. <strong>Device setup</strong> shows them, one page per topic. There you change the device name, the Wi-Fi, the passwords, the bookmarks and the wallpaper directly. The admin password is enough for the desktop, the bookmarks and the apps. Everything else needs the main password.",
            "Apps, rooms and printers, network drives and the school key change with the files on a stick. Put the new files on an installer stick. Sign in as <code>admin</code>, open <strong>Device setup</strong> and plug in the stick. The page <strong>USB stick</strong> shows one switch per file on the stick. <strong>Apply</strong> applies the files that are switched on and checks only these. The device never takes the device name of <code>device.json</code>. Everything that is switched off or not on the stick stays. Without <code>network.json</code> the device keeps its Wi-Fi, without <code>admin.json</code> its passwords.",
            "To remove <code>apps.json</code>, <code>desktop.json</code>, <code>rooms.json</code>, <code>netdrives.json</code> or <code>classroom.json</code> from a device, click <strong>Reset</strong> on the file's page in <strong>Device setup</strong>. For the school key the button is <strong>Remove</strong>. If the stick's <code>device.json</code> sets <code>role</code>, the device takes that role. Otherwise it keeps the role from <strong>Device setup</strong>.",
        ],
        "windows_head": "Editing the files on Windows",
        "windows": [
            "Open the files with Notepad: right-click, <em>Open with</em>. Best save as <strong>UTF-8</strong>, Notepad's default. A file saved as “Unicode” (UTF-16) works too.",
            "If Windows hides file extensions, a copy may end up as <code>apps.json.txt</code>. The installer still reads it as <code>apps.json</code>. Upper or lower case in the name does not matter.",
            "The wallpaper picture is next to <code>desktop.json</code>. It has the name the file gives, for example <code>wallpaper.jpg</code>.",
            "Eject the stick in Windows and only then pull it. Otherwise the files may not be written completely.",
        ],
    },
    "de": {
        "title": "Die Konfigurationsdateien – Goldfish OS",
        "description": "So wird der Installations-Stick von Goldfish OS eingerichtet: eine kleine Textdatei pro Thema, jede optional, mit Beispielen und einem Editor.",
        "h1": "Die Konfigurations&shy;dateien, <em>eine pro Thema</em>.",
        "lead": "Was auf den Installations-Stick gehört: WLAN, Passwörter, Apps, Lesezeichen, Hintergrundbild, Räume, Drucker, Netzlaufwerke und der Schulschlüssel der Klassenraum-Verwaltung. Jede Datei ist optional.",
        "intro_head": "Eine kleine Datei pro Thema, alle optional",
        "intro": [
            "Die Einstellungen für die Geräte sind kleine Textdateien (JSON) auf dem Laufwerk <strong>GOLDFISH</strong> des Sticks, eine pro Thema. <strong>Jede Datei ist optional.</strong> Ohne Datei gilt die Voreinstellung, oder die Funktion bleibt ausgeschaltet.",
            "Im Ordner <code>examples</code> auf jedem Stick liegt zu jeder Datei ein Beispiel. Die benötigten Beispiele auf die <strong>oberste Ebene</strong> des Laufwerks kopieren, neben <code>inventory.csv</code>. Dann mit dem Windows-Editor, TextEdit oder einem anderen Texteditor ändern.",
        ],
        "editor_head": "Einfacher: der Editor auf jeder Seite",
        "editor": "Die Seite jeder Datei hat einen Editor. Das Formular prüft die Datei mit den Regeln des Installers und lädt sie herunter. Nichts verlässt den Computer. Auf jedem Stick liegt außerdem <code>examples/config-editor.html</code>. Diese Seite bearbeitet alle neun Dateien und funktioniert ohne Netzwerk.",
        "files_head": "Die Dateien",
        "rules_head": "Regeln für jede Datei",
        "rules": [
            "Es zählen nur Dateien auf der obersten Ebene des Laufwerks GOLDFISH. Andere Dateien und Ordner beachtet der Installer nicht.",
            "Texte stehen in doppelten Anführungszeichen, <code>true</code>/<code>false</code> und Zahlen ohne. Zwischen den Einträgen steht ein Komma, nach dem letzten keins. Kommentare gehen nicht.",
            "Jede Datei beginnt mit <code>\"version\": 1</code>.",
            "Der Installer lehnt unbekannte Schlüssel ab. So fällt ein Tippfehler auf.",
            "Der Installer prüft alle Dateien, bevor er etwas fragt oder löscht. Lässt sich eine Datei nicht verwenden, nennt er Datei, Zeile und Grund und hält an.",
        ],
        "later_head": "Die Einstellungen installierter Geräte ändern",
        "later": [
            "Jedes Gerät behält seine Dateien, aber nicht <code>admin.json</code> und nicht das WLAN-Passwort. Die <strong>Geräte-Einrichtung</strong> zeigt sie, eine Seite pro Thema. Gerätename, WLAN, Passwörter, Lesezeichen und Hintergrundbild lassen sich dort direkt ändern. Für Desktop, Lesezeichen und Apps reicht das Admin-Passwort. Alles andere verlangt das Hauptpasswort.",
            "Apps, Räume und Drucker, Netzlaufwerke und der Schulschlüssel ändern sich mit den Dateien auf einem Stick. Die neuen Dateien auf einen Installations-Stick legen. Als <code>admin</code> anmelden, die <strong>Geräte-Einrichtung</strong> öffnen und den Stick einstecken. Die Seite <strong>USB-Stick</strong> zeigt einen Schalter pro Datei auf dem Stick. <strong>Übernehmen</strong> übernimmt die eingeschalteten Dateien und prüft nur diese. Den Gerätenamen aus <code>device.json</code> übernimmt das Gerät nie. Was ausgeschaltet ist oder nicht auf dem Stick liegt, bleibt. Ohne <code>network.json</code> behält das Gerät sein WLAN, ohne <code>admin.json</code> seine Passwörter.",
            "Um <code>apps.json</code>, <code>desktop.json</code>, <code>rooms.json</code>, <code>netdrives.json</code> oder <code>classroom.json</code> von einem Gerät zu entfernen, in der <strong>Geräte-Einrichtung</strong> auf der Seite der Datei auf <strong>Zurücksetzen</strong> klicken. Beim Schulschlüssel heißt der Knopf <strong>Entfernen</strong>. Setzt die <code>device.json</code> des Sticks <code>role</code>, übernimmt das Gerät diese Rolle. Sonst behält es die Rolle aus der <strong>Geräte-Einrichtung</strong>.",
        ],
        "windows_head": "Die Dateien unter Windows bearbeiten",
        "windows": [
            "Die Dateien mit dem Windows-Editor öffnen: Rechtsklick, <em>Öffnen mit</em>. Am besten als <strong>UTF-8</strong> speichern. Das ist die Voreinstellung des Editors. Eine als „Unicode“ (UTF-16) gespeicherte Datei geht auch.",
            "Blendet Windows die Dateiendungen aus, heißt eine Kopie vielleicht <code>apps.json.txt</code>. Der Installer liest sie trotzdem als <code>apps.json</code>. Groß- und Kleinschreibung im Namen sind egal.",
            "Das Hintergrundbild liegt neben <code>desktop.json</code>. Es trägt den Namen, den die Datei nennt, zum Beispiel <code>wallpaper.jpg</code>.",
            "Den Stick in Windows auswerfen und erst dann abziehen. Sonst sind die Dateien vielleicht nicht vollständig geschrieben.",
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
    is the key of the page (install, overview, a topic, editor, a guide's path)."""
    ui = UI[lang]
    prefix = "de/" if lang == "de" else ""
    target = {"install": prefix + "install/", "overview": prefix + "config/"}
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
        # The preview shown when a link to the page is shared.
        '  <meta property="og:type" content="website">',
        '  <meta property="og:site_name" content="Goldfish OS">',
        '  <meta property="og:locale" content="' + ("de_DE" if lang == "de" else "en_GB") + '">',
        '  <meta property="og:title" content="' + title + '">',
        '  <meta property="og:description" content="' + description + '">',
        '  <meta property="og:url" content="' + SITE + here + '">',
        '  <meta property="og:image" content="' + SITE + "img/og-" + lang + '.jpg">',
        '  <meta property="og:image:width" content="1200">',
        '  <meta property="og:image:height" content="630">',
        '  <meta name="twitter:card" content="summary_large_image">',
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
        '        <picture><source media="(max-width: 40rem)" srcset="' + root + 'img/mark.svg" width="44" height="44"><img src="' + root + 'img/logo-dark.svg" alt="Goldfish OS" width="160" height="44"></picture>',
        "      </a>",
        '      <div class="header-links">',
        '        <nav class="site-nav" aria-label="' + ui["main_nav"] + '">',
        '          <a href="' + rel(here, ("de/" if lang == "de" else "") + "install/") + '" aria-current="true">' + ui["docs"] + "</a>",
        '          <a href="' + home + '#download">' + ui["download"] + "</a>",
        "        </nav>",
        '        <nav class="lang-switch" aria-label="' + ui["language"] + '">',
    ]
    if lang == "en":
        head += ['          <a href="./" hreflang="en" lang="en" aria-current="page" data-set-lang="en"><span class="lang-long">English</span><span class="lang-short" aria-hidden="true">EN</span></a>',
                 '          <a href="' + rel(here, other) + '" hreflang="de" lang="de" data-set-lang="de"><span class="lang-long">Deutsch</span><span class="lang-short" aria-hidden="true">DE</span></a>']
    else:
        head += ['          <a href="' + rel(here, other) + '" hreflang="en" lang="en" data-set-lang="en"><span class="lang-long">English</span><span class="lang-short" aria-hidden="true">EN</span></a>',
                 '          <a href="./" hreflang="de" lang="de" aria-current="page" data-set-lang="de"><span class="lang-long">Deutsch</span><span class="lang-short" aria-hidden="true">DE</span></a>']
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
        if "table" in part:
            # A table; below 40rem each row becomes a block, each cell with
            # its column's name (data-label).
            head = [text(h) for h in part["table"]["head"]]
            inner += ['<div class="card guide-table">', '  <table>',
                      "    <thead><tr>" + "".join('<th scope="col">' + h + "</th>" for h in head) + "</tr></thead>",
                      "    <tbody>"]
            for row in part["table"]["rows"]:
                cells = [text(c) if isinstance(c, tuple) else c for c in row]
                inner.append("      <tr>" + "".join('<td data-label="' + E(re.sub(r"<[^>]+>", "", h)) + '">' + c + "</td>"
                                                    for h, c in zip(head, cells)) + "</tr>")
            inner += ["    </tbody>", "  </table>", "</div>"]
        if "facts" in part:
            inner += ['<ul class="guide-facts">'] + ["  <li>" + text(f) + "</li>" for f in part["facts"]] + ["</ul>"]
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


WALLPAPER_ROW = re.compile(r"^\|\s*`([^`]+)\.(?:jpg|png)`\s*\|\s*([^|,]+?)\s*,\s*([^|]+?)\s*\|")
EDITOR_SCRIPT = os.path.join(REPO, "site", "assets", "config-editor.js")


def editor_script():
    """site/assets/config-editor.js with its WALLPAPERS line written from
    the table of config/WALLPAPER-CREDITS.md (the selection in the image)."""
    rows = []
    with open(os.path.join(REPO, "config", "WALLPAPER-CREDITS.md"), encoding="utf-8") as f:
        for line in f:
            match = WALLPAPER_ROW.match(line.strip())
            if match:
                rows.append([match.group(1), match.group(3), match.group(2)])
    with open(EDITOR_SCRIPT, encoding="utf-8") as f:
        text = f.read()
    line = "  var WALLPAPERS = " + json.dumps(rows, ensure_ascii=False) + ";\n"
    new, count = re.subn(r"^  var WALLPAPERS = .*;\n", lambda _m: line, text, count=1, flags=re.M)
    if count != 1:
        raise SystemExit("site-docs: site/assets/config-editor.js has no line \"  var WALLPAPERS = ...;\".")
    return new


def editor_page():
    """installer/stick/config-editor.html: build/config-editor.html.in with the shared
    parts inlined (<!-- inline: PATH --> becomes the file in a <script> or
    <style> element) and its Content-Security-Policy."""
    with open(EDITOR_TEMPLATE, encoding="utf-8") as f:
        text = f.read()

    def inline(match):
        path = match.group(1)
        if os.path.join(REPO, path) == EDITOR_SCRIPT:
            content = editor_script()
        else:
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
    files = {EDITOR_PAGE: editor_page(), EDITOR_SCRIPT: editor_script()}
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
