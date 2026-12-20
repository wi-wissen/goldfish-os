PAGE = {
    "path": "server/backup/", "order": 90,
    "nav": ("Sicherung", "Backup"),
    "summary": ("Konten, Gruppen, Einstellungen, Geräteliste und auf Wunsch alle Dateien in eine Datei sichern und auf einem Server wiederherstellen.",
                "Save accounts, groups, settings, the device list and, if wanted, all files into one file and restore them on a server."),
    "title": ("Sicherung des Schulservers – Goldfish OS", "Backup of the school server – Goldfish OS"),
    "description": (
        "Die Sicherung des Schulservers von Goldfish OS: eine Datei mit Konten, Gruppen, Einstellungen, Geräteliste und auf Wunsch allen Dateien, erstellt und wiederhergestellt in der Geräte-Einrichtung.",
        "The backup of the school server of Goldfish OS: one file with accounts, groups, settings, the device list and, if wanted, all files, created and restored in Device setup."),
    "h1": ("Den Server <em>sichern</em>.", "<em>Back up</em> the server."),
    "lead": ("Eine Datei enthält, was der Server weiß: Konten, Gruppen, Einstellungen, die Geräte und auf Wunsch alle Dateien. Damit übernimmt ein anderes Gerät seine Arbeit.",
             "One file holds what the server knows: accounts, groups, settings, the devices and, if wanted, all files. With it another device takes over its work."),
    "sections": [
        {
            "id": "steps", "eyebrow": ("Schritt für Schritt", "Step by step"),
            "heading": ("Erstellen und wiederherstellen", "Create and restore"),
            "steps": [
                {
                    "id": "create", "title": ("Sicherung erstellen", "Create the backup"),
                    "text": (
                        "<p>Auf dem Server in der <em>Geräte-Einrichtung</em>, Seite <em>Server</em>, ganz unten: <em>Mit Dateien</em> an oder aus, dann <em>Sicherung erstellen</em> und einen Ort wählen, am besten einen USB-Stick oder eine USB-Festplatte.</p>\n<p>Mit Dateien wird die Datei so groß wie alle Dateien des Servers zusammen. Ein Stick mit FAT32 nimmt höchstens 4 GB; für mehr exFAT oder ext4.</p>",
                        "<p>On the server in <em>Device setup</em>, page <em>Server</em>, at the very bottom: <em>Mit Dateien</em> (with files) on or off, then <em>Sicherung erstellen</em> (create backup) and choose a place, best a USB stick or a USB disk.</p>\n<p>With files the file becomes as large as all files of the server together. A stick with FAT32 takes at most 4 GB; for more, exFAT or ext4.</p>"),
                    "shots": [{
                        "img": "backup", "src": "backup-group", "crop": ["window", 350, 475, 640, 195],
                        "alt": ("Geräte-Einrichtung auf dem Server, Seite Server: unten die Gruppe Sicherung mit dem Schalter Mit Dateien und den Knöpfen Sicherung erstellen und Aus Sicherung wiederherstellen.",
                                "Device setup on the server, page Server: at the bottom the group Sicherung (backup) with the switch Mit Dateien and the buttons Sicherung erstellen and Aus Sicherung wiederherstellen."),
                        "caption": ("Die Gruppe <em>Sicherung</em> unten auf der Seite <em>Server</em>.", "The group <em>Sicherung</em> at the bottom of the page <em>Server</em>."),
                    }],
                },
                {
                    "id": "wait", "title": ("Warten", "Wait"),
                    "text": (
                        "<p>Mit vielen Dateien dauert es eine Weile. Fertig ist die Sicherung, wenn unten <em>Sicherung gespeichert.</em> steht.</p>\n<p><strong>Die Datei enthält das WLAN-Passwort und mit Dateien alle Dateien.</strong> So sicher aufbewahren wie den Stick.</p>",
                        "<p>With many files it takes a while. The backup is done when <em>Sicherung gespeichert.</em> (backup saved) appears at the bottom.</p>\n<p><strong>The file holds the Wi-Fi password and, with files, all files.</strong> Keep it as safe as the stick.</p>"),
                    "shots": [{
                        "img": "backup-busy", "src": "backup-busy", "crop": ["window", 330, 290, 420, 240],
                        "alt": ("Geräte-Einrichtung auf dem Server: der Dialog Sicherung wird erstellt mit einem drehenden Kreis.",
                                "Device setup on the server: the dialog Sicherung wird erstellt (creating backup) with a spinner."),
                        "caption": ("Die Sicherung wird erstellt.", "The backup is being created."),
                    }],
                },
                {
                    "id": "restore", "title": ("Wiederherstellen", "Restore"),
                    "text": (
                        "<p>Auf dem Server, der die Arbeit übernimmt: Schalter <em>Schulserver</em> an, <em>Aus Sicherung wiederherstellen</em>, die Datei wählen. Die Abfrage nennt Server und Zeit der Sicherung.</p>\n<p>Konten, Gruppen, Einstellungen und Geräteliste werden ersetzt, mit Dateien auch alle Dateien. Name, Rollen und Code des Servers bleiben.</p>",
                        "<p>On the server that takes over: switch <em>Schulserver</em> on, <em>Aus Sicherung wiederherstellen</em> (restore from backup), choose the file. The question names the server and time of the backup.</p>\n<p>Accounts, groups, settings and the device list are replaced, with files all files too. The server's name, roles and code stay.</p>"),
                    "shots": [{
                        "img": "restore-confirm", "src": "restore-confirm", "crop": ["window", 340, 255, 400, 315],
                        "alt": ("Geräte-Einrichtung auf dem neuen Server: die Frage Aus Sicherung wiederherstellen? mit dem Namen des alten Servers, der Zeit der Sicherung und dem Hinweis, dass Konten, Gruppen, Einstellungen, Geräteliste und alle Dateien ersetzt werden.",
                                "Device setup on the new server: the question Aus Sicherung wiederherstellen? (restore from backup?) with the old server's name, the time of the backup and that accounts, groups, settings, device list and all files are replaced."),
                        "caption": ("Vor dem Wiederherstellen.", "Before the restore."),
                    }],
                },
                {
                    "id": "change", "title": ("Danach: Server wechseln", "Then: change the server"),
                    "text": (
                        "<p>Für einen neuen Server auf dem alten <a href=\"{server}settings/#change\"><em>Server wechseln</em></a>. Die Geräte folgen von selbst; alle melden sich mit ihren Passwörtern an und finden ihre Dateien.</p>",
                        "<p>For a new server, on the old one <a href=\"{server}settings/#change\"><em>Server wechseln</em></a> (change server). The devices follow by themselves; everyone signs in with their own password and finds their files.</p>"),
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
                    "text": ("<p>Konten und Gruppen, die Einstellungen, wie der Server sie verteilt, und die Liste der verbundenen Geräte. Mit Dateien alle Ordner: die eigenen der Schüler:innen und Lehrer:innen, die der Gruppen und <em>Schule</em>.</p>",
                             "<p>Accounts and groups, the settings as the server distributes them, and the list of the connected devices. With files all folders: the own folders of pupils and teachers, those of the groups and <em>Schule</em>.</p>"),
                },
                {
                    "title": ("Nicht darin", "Not in it"),
                    "text": ("<p>Der Schlüssel aus <code>server.json</code>, der Name des Servers und sein Zertifikat. Passwörter stehen nicht lesbar darin, nur als Prüfwerte.</p>",
                             "<p>The key from <code>server.json</code>, the server's name and its certificate. Passwords are not readable in it, only as hashes.</p>"),
                },
                {
                    "title": ("Wer sie lesen kann", "Who can read it"),
                    "text": ("<p>Die Datei ist nicht verschlüsselt, wie die Daten auf dem Server. Wer sie hat, liest alle Dateien, auch die der Lehrer:innen, die in der App niemand öffnen kann.</p>",
                             "<p>The file is not encrypted, like the data on the server. Whoever has it reads all files, also those of the teachers, which nobody can open in the app.</p>"),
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
