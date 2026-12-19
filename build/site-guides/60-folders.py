PAGE = {
    "path": "server/folders/", "order": 60,
    "nav": ("Ordner und Dateien", "Folders and files"),
    "summary": ("Eigener Ordner, Gruppenordner und Schulordner auf dem Server: wer was sieht, wer schreiben darf, wie viel Platz belegt ist.",
                "Own folder, group folders and school folder on the server: who sees what, who may write, how much space is used."),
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
                        "<p>Nach der Anmeldung in <strong>Meine Dateien</strong> stehen die Ordner im Menü neben der Uhr und in <em>Dateien</em>: <em>Eigene</em>, einer pro Gruppe und <em>Schule</em>.</p>\n<p>Beim Abmelden und beim Ausschalten sind sie wieder weg vom Gerät.</p>",
                        "<p>After signing in to <strong>Meine Dateien</strong> the folders are in the menu next to the clock and in <em>Files</em>: <em>Eigene</em> (own), one per group and <em>Schule</em> (school).</p>\n<p>At sign-out and at power-off they are gone from the device again.</p>"),
                    "shots": [{
                        "img": "folders-menu", "src": "meine-dateien-menu", "crop": [1400, 720, 520, 360], "narrow": True,
                        "alt": ("Das Menü neben der Uhr, geöffnet am Benutzernamen mit dem grünen Punkt: die Ordner Eigene, 7a, Chor und Schule, darunter Dateien öffnen, Passwort ändern und Abmelden.",
                                "The menu next to the clock, opened at the username with the green dot: the folders Eigene, 7a, Chor and Schule, below them Dateien öffnen, Passwort ändern and Abmelden."),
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
                        "<p>Jede Gruppe hat einen Ordner. Die Seite <em>Gruppen</em> der App <strong>Schulserver</strong> zeigt sie mit ihren Mitgliedern; <em>Gruppe anlegen</em> macht eine neue.</p>",
                        "<p>Every group has a folder. The page <em>Gruppen</em> of the app <strong>Schulserver</strong> shows them with their members; <em>Gruppe anlegen</em> creates a new one.</p>"),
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
                        "<p>Auf der Seite <em>Ordner</em> pro Gruppenordner und für <em>Schule</em> wählen: <em>alle</em> oder <em>nur Lehrer:innen</em>.</p>\n<p>Den Ordner einer Schüler:in kann der Admin hier öffnen; das wird protokolliert. Ordner von Lehrer:innen nicht.</p>",
                        "<p>On the page <em>Ordner</em> (folders) choose per group folder and for <em>Schule</em>: <em>alle</em> (everyone) or <em>nur Lehrer:innen</em> (teachers only).</p>\n<p>The admin can open a pupil's folder here; that is logged. Teachers' folders cannot be opened.</p>"),
                    "shots": [{
                        "img": "folders", "src": "app-ordner", "crop": ["window", 260, 0, 920, 660],
                        "alt": ("Die App Schulserver, Seite Ordner: Eigene Ordner, die Gruppenordner 7a, 7b und Chor und der Ordner Schule, jeweils mit der Auswahl, wer schreiben darf, darunter die Suche nach dem Ordner einer Person.",
                                "The app Schulserver, page Ordner: own folders, the group folders 7a, 7b and Chor and the folder Schule, each with the choice who may write, below it the search for a person's folder."),
                        "caption": ("Die Seite <em>Ordner</em>.", "The page <em>Ordner</em>."),
                    }],
                },
                {
                    "id": "space", "title": ("Wer belegt wie viel", "Who uses how much"),
                    "text": (
                        "<p>Die Seite <em>Speicher</em> sortiert Konten und Gruppenordner nach belegtem Platz und nennt die größte Datei.</p>",
                        "<p>The page <em>Speicher</em> (space) sorts accounts and group folders by used space and names the largest file.</p>"),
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
                        "<p>Unter 5 GiB freiem Platz sind alle Ordner nur noch lesbar, bis wieder Platz ist. Die App sagt es oben auf der Seite.</p>",
                        "<p>Below 5 GiB of free space all folders are read-only until there is space again. The app says so at the top of the page.</p>"),
                    "shots": [{
                        "img": "space-full", "src": "app-speicher-voll", "crop": ["window", 260, 0, 920, 320],
                        "alt": ("Die Seite Speicher mit dem Hinweis Speicher fast voll, alle Ordner sind nur noch lesbar; der freie Platz steht in Rot.",
                                "The page Speicher with the note Speicher fast voll, all folders are read-only; the free space is shown in red."),
                        "caption": ("<em>Speicher fast voll</em>: nur noch lesbar.", "<em>Speicher fast voll</em> (almost full): read-only."),
                    }],
                },
            ],
            "callout": (
                "<p>Wird ein Konto gelöscht, bleiben seine Dateien noch 30 Tage auf dem Server. Kontingente pro Person gibt es nicht.</p>",
                "<p>When an account is deleted, its files stay on the server for 30 more days. There are no quotas per person.</p>"),
        },
    ],
}
