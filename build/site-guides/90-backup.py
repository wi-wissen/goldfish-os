PAGE = {
    "path": "server/backup/", "order": 90,
    "nav": ("Sicherung", "Backup"),
    "summary": ("Einstellungen und Geräteliste des Servers in eine Datei sichern und auf einem Server wiederherstellen.",
                "Save the server's settings and device list into one file and restore them on a server."),
    "title": ("Sicherung des Schulservers – Goldfish OS", "Backup of the school server – Goldfish OS"),
    "description": (
        "Die Sicherung des Schulservers von Goldfish OS: eine Datei mit den Einstellungen und der Geräteliste, erstellt und wiederhergestellt in der Geräte-Einrichtung.",
        "The backup of the school server of Goldfish OS: one file with the settings and the device list, created and restored in Device setup."),
    "h1": ("Den Server <em>sichern</em>.", "<em>Back up</em> the server."),
    "lead": ("Eine Datei enthält, was der Server verteilt und welche Geräte er kennt. Damit übernimmt ein anderes Gerät seine Arbeit.",
             "One file holds what the server distributes and which devices it knows. With it another device takes over its work."),
    "sections": [
        {
            "id": "steps", "eyebrow": ("Schritt für Schritt", "Step by step"),
            "heading": ("Erstellen und wiederherstellen", "Create and restore"),
            "steps": [
                {
                    "id": "create", "title": ("Sicherung erstellen", "Create the backup"),
                    "text": (
                        "<p>Auf dem Server in der <em>Geräte-Einrichtung</em>, Seite <em>Server</em>, ganz unten <em>Sicherung erstellen</em> und einen Ort wählen, am besten einen USB-Stick.</p>\n<p><strong>Die Datei enthält das WLAN-Passwort.</strong> So sicher aufbewahren wie den Stick.</p>",
                        "<p>On the server in <em>Device setup</em>, page <em>Server</em>, at the very bottom <em>Sicherung erstellen</em> (create backup) and choose a place, best a USB stick.</p>\n<p><strong>The file holds the Wi-Fi password.</strong> Keep it as safe as the stick.</p>"),
                    "shots": [{
                        "img": "backup", "src": "distribute-on", "crop": ["window", 350, 455, 640, 180],
                        "alt": ("Geräte-Einrichtung auf dem Server, Seite Server: unten die Gruppe Sicherung mit den Knöpfen Sicherung erstellen und Aus Sicherung wiederherstellen.",
                                "Device setup on the server, page Server: at the bottom the group Sicherung (backup) with the buttons Sicherung erstellen and Aus Sicherung wiederherstellen."),
                        "caption": ("Die Gruppe <em>Sicherung</em> unten auf der Seite <em>Server</em>.", "The group <em>Sicherung</em> at the bottom of the page <em>Server</em>."),
                    }],
                },
                {
                    "id": "restore", "title": ("Wiederherstellen", "Restore"),
                    "text": (
                        "<p>Auf dem Server, der die Arbeit übernimmt: <em>Aus Sicherung wiederherstellen</em>, die Datei wählen und bestätigen.</p>\n<p>Seine Einstellungen und seine Geräteliste werden ersetzt. Name, Rollen und Code des Servers bleiben.</p>",
                        "<p>On the server that takes over: <em>Aus Sicherung wiederherstellen</em> (restore from backup), choose the file and confirm.</p>\n<p>Its settings and its device list are replaced. The server's name, roles and code stay.</p>"),
                },
            ],
        },
        {
            "id": "content", "eyebrow": ("Gut zu wissen", "Good to know"),
            "heading": ("Was in der Datei steht", "What the file holds"),
            "fork": True,
            "cards": [
                {
                    "title": ("Darin", "In it"),
                    "text": ("<p>Die Einstellungen, wie der Server sie verteilt, und die Liste der verbundenen Geräte.</p>",
                             "<p>The settings as the server distributes them, and the list of the connected devices.</p>"),
                },
                {
                    "title": ("Nicht darin", "Not in it"),
                    "text": ("<p>Der Schlüssel aus <code>server.json</code>, der Name des Servers und sein Zertifikat. Das Admin-Passwort steht nicht lesbar darin, nur als Prüfwert.</p>",
                             "<p>The key from <code>server.json</code>, the server's name and its certificate. The admin password is not readable in it, only as a hash.</p>"),
                },
                {
                    "title": ("Wozu", "What for"),
                    "text": ("<p>Für den <a href=\"{server}settings/#change\">Wechsel auf einen neuen Server</a>, und für den Fall, dass der Server ausfällt.</p>",
                             "<p>For the <a href=\"{server}settings/#change\">change to a new server</a>, and in case the server fails.</p>"),
                },
            ],
        },
    ],
}
