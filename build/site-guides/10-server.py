PAGE = {
    "path": "server/", "order": 10,
    "nav": ("Überblick", "Overview"),
    "summary": ("", ""),
    "title": ("Schulserver – Goldfish OS", "School server – Goldfish OS"),
    "description": (
        "Der Schulserver von Goldfish OS ist ein Gerät der Schule. Er kennt die anderen Geräte, verteilt die Einstellungen und speichert Updates zwischen. Optional.",
        "The school server of Goldfish OS is one device of the school. It knows the other devices, distributes the settings and caches updates. Optional."),
    "h1": ("Der <em>Schulserver</em>.", "The <em>school server</em>."),
    "lead": (
        "Der Schulserver ist ein Goldfish-Gerät der Schule. Er kennt alle anderen Geräte, verteilt die Einstellungen und hält Updates bereit. Ohne Schulserver läuft jedes Gerät wie bisher.",
        "The school server is one Goldfish device of the school. It knows all the other devices, distributes the settings and keeps updates ready. Without a school server every device works as before."),
    "sections": [
        {
            "id": "roles", "eyebrow": ("Zwei Rollen", "Two roles"),
            "heading": ("Ein Schalter pro Rolle", "One switch per role"),
            "intro": (
                "Als <code>admin</code> anmelden und die <em>Geräte-Einrichtung</em> öffnen. Auf der Seite <em>Server</em> hat jede Rolle einen Schalter. Jedes Goldfish-Gerät kann beide Rollen übernehmen. Eine eigene Installation ist nicht nötig.",
                "Sign in as <code>admin</code> and open <em>Device setup</em>. On the page <em>Server</em> each role has a switch. Any Goldfish device can take both roles. There is no separate installation."),
            "steps": [
                {
                    "id": "role-server", "title": ("Schulserver", "Schulserver, the school server"),
                    "tag": ("Einer pro Schule", "One per school"),
                    "text": (
                        "<p>Der Schulserver führt die Liste aller Geräte, verteilt die Einstellungen und kennt die Zwischenspeicher.</p>\n<p>Dafür ein Gerät wählen, das immer läuft und am Netzwerkkabel hängt. Es gehört in einen abgeschlossenen Raum. Konten und Dateien liegen unverschlüsselt auf seiner Festplatte.</p>",
                        "<p>The school server keeps the list of all devices, distributes the settings and knows the caches.</p>\n<p>Choose a device that is always on and connected by cable. It belongs in a locked room. Accounts and files are unencrypted on its disk.</p>"),
                    "shots": [{
                        "img": "overview-server", "src": "server-role", "crop": "window",
                        "alt": ("Geräte-Einrichtung, Seite Server: Der Schalter Schulserver ist an, darunter der Code zum Vergleichen, die Gruppe Verbundene Geräte und die Sicherung.",
                                "Device setup, page Server: the switch Schulserver is on, below it the code to compare, the group of connected devices and the backup."),
                        "caption": ("Der Schalter <em>Schulserver</em> ist an.", "The switch <em>Schulserver</em> is on."),
                    }],
                },
                {
                    "id": "role-cache", "title": ("Updates zwischenspeichern", "Updates zwischenspeichern, the cache"),
                    "tag": ("Etwa einer pro Raum", "About one per room"),
                    "text": (
                        "<p>Ein Zwischenspeicher lädt System und Apps einmal aus dem Internet. Die anderen Geräte holen sie von ihm.</p>\n<p>Das geht mit und ohne Schulserver.</p>",
                        "<p>A cache downloads the system and the apps from the internet once. The other devices get them from it.</p>\n<p>This works with and without a school server.</p>"),
                    "shots": [{
                        "img": "overview-cache", "src": "cache-on", "crop": "window",
                        "alt": ("Geräte-Einrichtung, Seite Server: Der Schalter Updates zwischenspeichern ist an, darunter steht, wie viel Speicher belegt ist.",
                                "Device setup, page Server: the switch Updates zwischenspeichern is on, below it how much space is used."),
                        "caption": ("Der Schalter <em>Updates zwischenspeichern</em> ist an.", "The switch <em>Updates zwischenspeichern</em> is on."),
                    }],
                },
            ],
        },
        {
            "id": "guides", "eyebrow": ("Anleitungen", "Guides"),
            "heading": ("Schritt für Schritt", "Step by step"),
            "pages": True, "fork": True,
            "note": (
                "Die Bildschirmfotos stammen aus dem automatischen Test in virtuellen Maschinen. Alle Namen sind erfunden. Technische Einzelheiten stehen in der <a href=\"https://github.com/wi-wissen/goldfish-os#serverjson\" hreflang=\"en\">README auf GitHub</a> (Englisch).",
                "The screenshots come from the automatic test in virtual machines. All names are invented. Technical details are in the <a href=\"https://github.com/wi-wissen/goldfish-os#serverjson\">README on GitHub</a>."),
        },
    ],
}
