PAGE = {
    "path": "server/folders/", "order": 60,
    "nav": ("Ordner und Dateien", "Folders and files"),
    "summary": (
        "Eigener Ordner, Gruppenordner und Schulordner auf dem Schulserver: wer was sieht, wer schreiben darf, wie viel Speicher belegt ist.",
        "Own folder, group folders and school folder on the school server: who sees what, who may write, how much space is used."),
    "title": ("Ordner und Dateien auf dem Schulserver – Goldfish OS", "Folders and files on the school server – Goldfish OS"),
    "description": (
        "Die Ordner des Schulservers von Goldfish OS: eigener Ordner, Gruppenordner und der Ordner Schule, Schreibrechte, belegter Speicher und was bei vollem Speicher passiert.",
        "The folders of the school server of Goldfish OS: own folder, group folders and the folder Schule, who may write, used space and what happens when the disk is full."),
    "h1": ("Ordner und <em>Dateien</em>.", "Folders and <em>files</em>."),
    "lead": ("Wer sich anmeldet, hat seine Ordner auf jedem Gerät der Schule. Die Dateien liegen auf dem Schulserver, nicht auf dem Gerät.",
             "Whoever signs in has their folders on every device of the school. The files are on the school server, not on the device."),
    "sections": [
        {
            "id": "use", "eyebrow": ("Für alle", "For everyone"),
            "heading": ("Die eigenen Ordner", "Your own folders"),
            "steps": [
                {
                    "id": "mine", "title": ("Anmelden, Ordner öffnen", "Sign in, open the folders"),
                    "text": (
                        "<p>In <strong>Meine Dateien</strong> anmelden. Danach stehen die Ordner im Menü neben der Uhr und in <em>Dateien</em>: <em>Persönlicher Ordner</em>, ein Ordner pro Gruppe und <em>Schule</em>.</p>\n<p>Nach dem Abmelden und nach dem Ausschalten sind die Ordner nicht mehr auf dem Gerät.</p>",
                        "<p>Sign in to <strong>My files</strong> (Meine Dateien). After that the folders are in the menu next to the clock and in <em>Files</em>: <em>Persönlicher Ordner</em> (personal folder), one folder per group and <em>Schule</em> (school).</p>\n<p>After sign-out and after power-off the folders are no longer on the device.</p>"),
                    "shots": [{
                        "img": "folders-menu", "src": "meine-dateien-menu", "crop": [1400, 672, 520, 408], "narrow": True,
                        "alt": ("Das Menü neben der Uhr, geöffnet am Benutzernamen mit dem grünen Punkt: die Ordner Persönlicher Ordner, 7a, Chor und Schule, darunter Dateien öffnen, Darstellung, Passwort ändern und Abmelden.",
                                "The menu next to the clock, opened at the username with the green dot: the folders Persönlicher Ordner, 7a, Chor and Schule, below them Dateien öffnen, Darstellung, Passwort ändern and Abmelden."),
                        "caption": ("Die eigenen Ordner im Menü neben der Uhr.", "Your folders in the menu next to the clock."),
                    }],
                },
            ],
        },
        {
            "id": "admin", "eyebrow": ("Für Admins", "For admins"),
            "heading": ("Ordner und Speicher verwalten", "Manage folders and space"),
            "fork": True,
            "steps": [
                {
                    "id": "groups", "title": ("Gruppen", "Groups"),
                    "text": (
                        "<p>Jede Gruppe hat einen Ordner. In der App <strong>Schulserver</strong> zeigt die Seite <em>Gruppen</em> alle Gruppen mit ihren Mitgliedern. <em>Gruppe anlegen</em> legt eine neue Gruppe an.</p>",
                        "<p>Every group has a folder. In the app <strong>School server</strong> (Schulserver) the page <em>Gruppen</em> shows all groups with their members. <em>Gruppe anlegen</em> creates a new group.</p>"),
                    "shots": [{
                        "img": "groups", "src": "app-gruppen", "crop": ["window", 260, 0, 920, 250],
                        "alt": ("Die App Schulserver, Seite Gruppen: die Gruppen 7a, 7b und Chor mit der Zahl ihrer Schüler:innen und Lehrer:innen, oben der Knopf Gruppe anlegen.",
                                "The app Schulserver, page Gruppen: the groups 7a, 7b and Chor with the number of their pupils and teachers, at the top the button Gruppe anlegen."),
                        "caption": ("Die Seite <em>Gruppen</em>.", "The page <em>Gruppen</em>."),
                    }],
                },
                {
                    "id": "write", "title": ("Wer schreiben darf", "Who may write"),
                    "text": (
                        "<p>Auf der Seite <em>Ordner</em> für jeden Gruppenordner und für <em>Schule</em> wählen, wer schreiben darf: <em>alle</em> oder <em>nur Lehrer:innen</em>.</p>\n<p>Der Admin kann hier den Ordner einer Schüler:in öffnen. Der Schulserver protokolliert das. Ordner von Lehrer:innen kann der Admin nicht öffnen.</p>",
                        "<p>On the page <em>Ordner</em> (folders) choose for every group folder and for <em>Schule</em> who may write: <em>alle</em> (everyone) or <em>nur Lehrer:innen</em> (teachers only).</p>\n<p>The admin can open a pupil's folder here. The school server logs that. The admin cannot open teachers' folders.</p>"),
                    "shots": [{
                        "img": "folders", "src": "app-ordner", "crop": ["window", 260, 0, 920, 660],
                        "alt": ("Die App Schulserver, Seite Ordner: unter Eigene Ordner der Eintrag Persönlicher Ordner, die Gruppenordner 7a, 7b und Chor und der Ordner Schule, jeweils mit der Auswahl, wer schreiben darf, darunter die Suche nach dem Ordner einer Person.",
                                "The app Schulserver, page Ordner: under Eigene Ordner the entry Persönlicher Ordner, the group folders 7a, 7b and Chor and the folder Schule, each with the choice who may write, below it the search for a person's folder."),
                        "caption": ("Die Seite <em>Ordner</em>.", "The page <em>Ordner</em>."),
                    }],
                },
                {
                    "id": "space", "title": (
                                       "Wer wie viel Speicher belegt",
                                       "Who uses how much space"),
                    "text": (
                        "<p>Die Seite <em>Speicher</em> sortiert Konten und Gruppenordner nach belegtem Speicher. Zu jedem Eintrag nennt sie die größte Datei.</p>",
                        "<p>The page <em>Speicher</em> (space) sorts accounts and group folders by used space. For every entry it names the largest file.</p>"),
                    "shots": [{
                        "img": "space", "src": "app-speicher", "crop": ["window", 260, 0, 920, 720],
                        "alt": ("Die App Schulserver, Seite Speicher: oben belegter und freier Platz, darunter Konten und Gruppenordner nach Größe, zuoberst der Gruppenordner 7a mit seiner größten Datei.",
                                "The app Schulserver, page Speicher: at the top used and free space, below it accounts and group folders by size, first the group folder 7a with its largest file."),
                        "caption": ("Die Seite <em>Speicher</em>.", "The page <em>Speicher</em>."),
                    }],
                },
                {
                    "id": "full", "title": ("Wenn der Speicher fast voll ist", "When the disk is almost full"),
                    "text": (
                        "<p>Sind weniger als 5 GiB frei, lassen sich alle Ordner nur noch lesen. Die App meldet das oben auf der Seite. Sobald wieder mehr frei ist, lässt sich wieder schreiben.</p>",
                        "<p>With less than 5 GiB free, all folders are read-only. The app says so at the top of the page. As soon as more is free again, writing works again.</p>"),
                    "shots": [{
                        "img": "space-full", "src": "app-speicher-voll", "crop": ["window", 260, 0, 920, 320],
                        "alt": ("Die Seite Speicher mit dem Hinweis Speicher fast voll, alle Ordner sind nur noch lesbar. Der freie Speicher steht in Rot.",
                                "The page Speicher with the note Speicher fast voll, all folders are read-only. The free space is shown in red."),
                        "caption": ("<em>Speicher fast voll</em>: nur noch lesbar.", "<em>Speicher fast voll</em> (almost full): read-only."),
                    }],
                },
            ],
            "callout": (
                "<p>Wird ein Konto gelöscht, bleiben seine Dateien noch 30 Tage auf dem Schulserver. Eine Obergrenze pro Person gibt es nicht.</p>",
                "<p>When an account is deleted, its files stay on the school server for 30 more days. There is no limit per person.</p>"),
        },
    ],
}
