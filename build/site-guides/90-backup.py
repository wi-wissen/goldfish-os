PAGE = {
    "path": "server/backup/", "order": 90,
    "nav": ("Sicherung", "Backup"),
    "summary": (
        "Konten, Gruppen, Einstellungen, Geräteliste und auf Wunsch alle Dateien in eine Datei sichern und auf einem Schulserver wiederherstellen.",
        "Save accounts, groups, settings, the device list and, if wanted, all files into one file and restore them on a school server."),
    "title": ("Sicherung des Schulservers – Goldfish OS", "Backup of the school server – Goldfish OS"),
    "description": (
        "Die Sicherung des Schulservers von Goldfish OS: eine Datei mit Konten, Gruppen, Einstellungen, Geräteliste und auf Wunsch allen Dateien, erstellt und wiederhergestellt in der Geräte-Einrichtung.",
        "The backup of the school server of Goldfish OS: one file with accounts, groups, settings, the device list and, if wanted, all files, created and restored in Device setup."),
    "h1": ("Den Server <em>sichern</em>.", "<em>Back up</em> the server."),
    "lead": (
        "Die Sicherung ist eine Datei mit Konten, Gruppen, Einstellungen, Geräteliste und auf Wunsch allen Dateien. Mit ihr übernimmt ein anderes Gerät die Arbeit des Schulservers.",
        "The backup is one file with accounts, groups, settings, the device list and, if wanted, all files. With it another device takes over the school server's work."),
    "sections": [
        {
            "id": "steps", "eyebrow": ("Schritt für Schritt", "Step by step"),
            "heading": ("Erstellen und wiederherstellen", "Create and restore"),
            "steps": [
                {
                    "id": "create", "title": ("Sicherung erstellen", "Create the backup"),
                    "text": (
                        "<p>Auf dem Schulserver die <em>Geräte-Einrichtung</em> öffnen. Ganz unten auf der Seite <em>Server</em> den Schalter <em>Mit Dateien</em> ein- oder ausschalten. Auf <em>Sicherung erstellen</em> klicken und einen Ort wählen, am besten einen USB-Stick oder eine USB-Festplatte.</p>\n<p>Mit Dateien wird die Sicherung so groß wie alle Dateien des Schulservers zusammen. Ein USB-Stick mit FAT32 speichert höchstens 4 GB pro Datei. Eine größere Sicherung braucht exFAT oder ext4.</p>",
                        "<p>On the school server open <em>Device setup</em>. At the very bottom of the page <em>Server</em> turn the switch <em>With files</em> (Mit Dateien) on or off. Click <em>Create backup</em> (Sicherung erstellen) and choose a place, best a USB stick or a USB disk.</p>\n<p>With files the backup becomes as large as all files of the school server together. A USB stick with FAT32 stores at most 4 GB per file. A larger backup needs exFAT or ext4.</p>"),
                    "shots": [{
                        "img": "backup", "src": "backup-group", "crop": ["window", 350, 475, 640, 195],
                        "alt": ("Geräte-Einrichtung auf dem Server, Seite Server: unten die Gruppe Sicherung mit dem Schalter Mit Dateien und den Knöpfen Sicherung erstellen und Aus Sicherung wiederherstellen.",
                                "Device setup on the server, page Server: at the bottom the group Sicherung (backup) with the switch Mit Dateien and the buttons Sicherung erstellen and Aus Sicherung wiederherstellen."),
                        "caption": ("Die Gruppe <em>Sicherung</em> unten auf der Seite <em>Server</em>.", "The group <em>Backup</em> (Sicherung) at the bottom of the page <em>Server</em>."),
                    }],
                },
                {
                    "id": "wait", "title": ("Warten", "Wait"),
                    "text": (
                        "<p>Mit vielen Dateien dauert die Sicherung eine Weile. Sie ist fertig, wenn unten <em>Sicherung gespeichert.</em> steht.</p>\n<p><strong>Die Sicherung enthält das WLAN-Passwort und mit Dateien alle Dateien.</strong> Sie so sicher aufbewahren wie den Installations-Stick.</p>",
                        "<p>With many files the backup takes a while. It is done when <em>Backup saved.</em> (Sicherung gespeichert.) appears at the bottom.</p>\n<p><strong>The backup holds the Wi-Fi password and, with files, all files.</strong> Keep it as safe as the installer stick.</p>"),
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
                        "<p>Auf dem Gerät, das die Arbeit übernimmt, den Schalter <em>Schulserver</em> einschalten. Auf <em>Aus Sicherung wiederherstellen</em> klicken und die Datei wählen. Eine Rückfrage nennt den Schulserver und die Zeit der Sicherung.</p>\n<p>Die Sicherung ersetzt Konten, Gruppen, Einstellungen und Geräteliste, mit Dateien auch alle Dateien. Name, Rollen und Code des Geräts bleiben.</p>",
                        "<p>On the device that takes over, turn on the switch <em>School server</em> (Schulserver). Click <em>Restore from backup</em> (Aus Sicherung wiederherstellen) and choose the file. A question names the school server and the time of the backup.</p>\n<p>The backup replaces accounts, groups, settings and the device list, with files all files too. The device's name, roles and code stay.</p>"),
                    "shots": [{
                        "img": "restore-confirm", "src": "restore-confirm", "crop": ["window", 340, 255, 400, 315],
                        "alt": ("Geräte-Einrichtung auf dem neuen Server: die Frage Aus Sicherung wiederherstellen? mit dem Namen des alten Servers, der Zeit der Sicherung und dem Hinweis, dass Konten, Gruppen, Einstellungen, Geräteliste und alle Dateien ersetzt werden.",
                                "Device setup on the new server: the question Aus Sicherung wiederherstellen? (restore from backup?) with the old server's name, the time of the backup and that accounts, groups, settings, device list and all files are replaced."),
                        "caption": ("Vor dem Wiederherstellen.", "Before the restore."),
                    }],
                },
                {
                    "id": "change", "title": (
                                        "Danach den Server wechseln",
                                        "Then change the server"),
                    "text": (
                        "<p>Soll ein neuer Schulserver den alten ersetzen, auf dem alten auf <a href=\"{server}settings/#change\"><em>Server wechseln</em></a> klicken. Die Geräte folgen von selbst. Alle melden sich mit ihrem bisherigen Passwort an und finden ihre Dateien.</p>",
                        "<p>If a new school server is to replace the old one, click <a href=\"{server}settings/#change\"><em>Change server</em></a> (Server wechseln) on the old one. The devices follow by themselves. Everyone signs in with the same password as before and finds their files.</p>"),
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
                    "text": (
                        "<p>Die Sicherung enthält Konten und Gruppen, die Einstellungen, die der Schulserver verteilt, und die Liste der verbundenen Geräte. Mit Dateien enthält sie auch alle Ordner: die eigenen Ordner der Schüler:innen und Lehrer:innen, die Gruppenordner und <em>Schule</em>.</p>",
                        "<p>The backup holds accounts and groups, the settings the school server distributes, and the list of the connected devices. With files it also holds all folders: the own folders of pupils and teachers, the group folders and <em>Schule</em>.</p>"),
                },
                {
                    "title": ("Nicht darin", "Not in it"),
                    "text": (
                        "<p>Die Sicherung enthält nicht den Verbindungsschlüssel aus <code>server.json</code>, nicht den Namen des Schulservers und nicht sein Zertifikat. Passwörter stehen nur als Prüfwerte darin, nicht lesbar.</p>",
                        "<p>The backup does not hold the pairing key from <code>server.json</code>, the school server's name or its certificate. Passwords are in it only as hashes, not readable.</p>"),
                },
                {
                    "title": ("Wer sie lesen kann", "Who can read it"),
                    "text": (
                        "<p>Die Sicherung ist nicht verschlüsselt, wie auch die Daten auf dem Schulserver. Wer sie hat, kann alle Dateien lesen. Das gilt auch für die Ordner der Lehrer:innen, die in der App niemand öffnen kann.</p>",
                        "<p>The backup is not encrypted, like the data on the school server. Whoever has it can read all files. That includes the teachers' folders, which nobody can open in the app.</p>"),
                },
                {
                    "title": ("Wozu", "What for"),
                    "text": (
                        "<p>Die Sicherung dient dem <a href=\"{server}settings/#change\">Wechsel auf einen neuen Schulserver</a>. Sie hilft auch, wenn der Schulserver ausfällt.</p>",
                        "<p>The backup serves the <a href=\"{server}settings/#change\">change to a new school server</a>. It also helps when the school server fails.</p>"),
                },
            ],
        },
    ],
}
