PAGE = {
    "path": "server/", "order": 10,
    "nav": ("Überblick", "Overview"),
    "summary": ("", ""),
    "title": ("Schulserver – Goldfish OS", "School server – Goldfish OS"),
    "description": (
        "Der Schulserver von Goldfish OS: ein Gerät der Schule, das die anderen kennt, ihnen die Einstellungen gibt und Updates zwischenspeichert. Optional.",
        "The school server of Goldfish OS: one device of the school that knows the others, hands them their settings and caches updates. Optional."),
    "h1": ("Der <em>Schulserver</em>.", "The <em>school server</em>."),
    "lead": (
        "Ein Goldfish-Gerät der Schule kennt alle anderen, gibt ihnen die Einstellungen und hält Updates im Haus bereit. Optional: Ohne ihn läuft jedes Gerät wie bisher.",
        "One Goldfish device of the school knows all the others, hands them their settings and keeps updates in the building. Optional: without it every device works as before."),
    "sections": [
        {
            "id": "roles", "eyebrow": ("Zwei Rollen", "Two roles"),
            "heading": ("Ein Schalter pro Rolle", "One switch per role"),
            "intro": (
                "Beide Rollen sind Schalter in der <em>Geräte-Einrichtung</em> des Kontos <code>admin</code>, Seite <em>Server</em>. Jedes Goldfish-Gerät kann sie übernehmen; es braucht keine eigene Installation.",
                "Both roles are switches in <em>Device setup</em> of the account <code>admin</code>, page <em>Server</em>. Any Goldfish device can take them; there is no separate installation."),
            "steps": [
                {
                    "id": "role-server", "title": ("Schulserver", "Schulserver, the school server"),
                    "tag": ("Einer pro Schule", "One per school"),
                    "text": (
                        "<p>Führt die Liste aller Geräte, verteilt die Einstellungen und kennt die Zwischenspeicher.</p>\n<p>Am besten ein Gerät, das immer läuft und am Kabel hängt. Es gehört in einen abgeschlossenen Raum: Konten und Dateien liegen unverschlüsselt auf seiner Festplatte.</p>",
                        "<p>Keeps the list of all devices, distributes the settings and knows the caches.</p>\n<p>Best a device that is always on and connected by cable. It belongs in a locked room: accounts and files lie unencrypted on its disk.</p>"),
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
                        "<p>Hält das System und die Apps für die anderen Geräte bereit. Jedes Update kommt nur einmal aus dem Internet.</p>\n<p>Geht mit und ohne Schulserver.</p>",
                        "<p>Keeps the system and the apps ready for the other devices. Every update comes from the internet only once.</p>\n<p>Works with and without a school server.</p>"),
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
                "Die Bildschirmfotos stammen aus dem automatischen Test in virtuellen Maschinen; alle Namen sind erfunden. Technische Einzelheiten stehen in der <a href=\"https://github.com/wi-wissen/goldfish-os#serverjson\" hreflang=\"en\">README auf GitHub</a> (Englisch).",
                "The screenshots come from the automatic test in virtual machines; all names are invented. Technical details are in the <a href=\"https://github.com/wi-wissen/goldfish-os#serverjson\">README on GitHub</a>."),
        },
    ],
}
