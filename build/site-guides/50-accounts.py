PAGE = {
    "path": "server/accounts/", "order": 50,
    "nav": ("Konten und Passwörter", "Accounts and passwords"),
    "summary": ("Konten für Schüler:innen und Lehrer:innen anlegen oder importieren, Passwortliste drucken, Passwörter neu setzen, die eigene Darstellung.",
                "Create or import accounts for pupils and teachers, print the password list, reset passwords, your own appearance."),
    "title": ("Konten und Passwörter auf dem Schulserver – Goldfish OS", "Accounts and passwords on the school server – Goldfish OS"),
    "description": (
        "Konten auf dem Schulserver von Goldfish OS: anlegen oder aus einer CSV-Datei importieren, Erstpasswörter als Liste, die erste Anmeldung und Passwort neu setzen durch Lehrer:innen.",
        "Accounts on the school server of Goldfish OS: create them or import a CSV file, first passwords as a list, the first sign-in, and teachers resetting a password."),
    "h1": ("Konten und <em>Passwörter</em>.", "Accounts and <em>passwords</em>."),
    "lead": ("Der Schulserver führt die Konten der Schule selbst. Schüler:innen und Lehrer:innen melden sich damit an jedem Gerät bei ihren Dateien an.",
             "The school server keeps the school's accounts itself. Pupils and teachers use them on any device to sign in to their files."),
    "sections": [
        {
            "id": "admin", "eyebrow": ("Für Admins", "For admins"),
            "heading": ("Konten anlegen", "Create the accounts"),
            "steps": [
                {
                    "id": "import", "title": ("Eine Liste importieren", "Import a list"),
                    "text": (
                        "<p>In der App <strong>Schulserver</strong>, Seite <em>Konten</em>, auf <em>Importieren</em> klicken und eine CSV-Datei wählen: Spalten <code>vorname</code>, <code>nachname</code>, <code>rolle</code>, dazu nach Wunsch <code>klasse</code> und <code>gruppen</code>.</p>\n<p>Die Vorschau zeigt, wer neu ist und was sich ändert. Erst <em>Übernehmen</em> legt die Konten an.</p>",
                        "<p>In the app <strong>Schulserver</strong>, page <em>Konten</em> (accounts), click <em>Importieren</em> and choose a CSV file: columns <code>vorname</code>, <code>nachname</code>, <code>rolle</code>, and if wanted <code>klasse</code> and <code>gruppen</code>.</p>\n<p>The preview shows who is new and what changes. Only <em>Übernehmen</em> (apply) creates the accounts.</p>"),
                    "shots": [{
                        "img": "accounts-import", "src": "app-konten-import", "crop": ["window", 200, 0, 790, 560],
                        "alt": ("Dialog Konten importieren: die gewählte Datei, drei Zahlen für neu, geändert und nicht mehr in der Quelle, darunter fünf neue Konten mit Rolle und Klasse.",
                                "The dialog Konten importieren: the chosen file, three numbers for new, changed and no longer in the source, below them five new accounts with role and class."),
                        "caption": ("Die Vorschau: fünf neue Konten.", "The preview: five new accounts."),
                    }],
                },
                {
                    "id": "list", "title": ("Die Konten der Schule", "The school's accounts"),
                    "text": (
                        "<p>Die Seite <em>Konten</em> zeigt alle mit Benutzername, Rolle und Gruppen. <em>Konto anlegen</em> legt ein einzelnes Konto von Hand an.</p>\n<p>Fehlt jemand beim nächsten Import, bleibt das Konto, wird gesperrt oder gelöscht: Das wählt der Admin in der Vorschau.</p>",
                        "<p>The page <em>Konten</em> shows all of them with username, role and groups. <em>Konto anlegen</em> creates a single account by hand.</p>\n<p>If someone is missing from the next import, the account stays, is locked or is deleted: the admin chooses in the preview.</p>"),
                    "shots": [{
                        "img": "accounts", "src": "app-konten", "crop": ["window", 260, 0, 920, 360],
                        "alt": ("Die App Schulserver, Seite Konten: fünf Konten mit Name, Benutzername, Rolle und Gruppen, darüber die Knöpfe Konto anlegen, Importieren und Passwortliste.",
                                "The app Schulserver, page Konten: five accounts with name, username, role and groups, above them the buttons Konto anlegen, Importieren and Passwortliste."),
                        "caption": ("Die Seite <em>Konten</em>.", "The page <em>Konten</em>."),
                    }],
                },
                {
                    "id": "passwords", "title": ("Die Passwortliste austeilen", "Hand out the password list"),
                    "text": (
                        "<p><em>Passwortliste</em> zeigt die Erstpasswörter, für die ganze Schule oder eine Klasse, zum Drucken oder als CSV-Datei.</p>\n<p>Ein Erstpasswort ist ein deutsches Wort und gilt für genau eine Anmeldung.</p>",
                        "<p><em>Passwortliste</em> shows the first passwords, for the whole school or one class, to print or as a CSV file.</p>\n<p>A first password is one German word and works for exactly one sign-in.</p>"),
                    "shots": [{
                        "img": "password-list", "src": "app-passwortliste", "crop": ["window", 190, 0, 800, 420],
                        "alt": ("Dialog Passwortliste: Auswahl Ganze Schule, darunter fünf Konten mit Name, Benutzername, Gruppe und Erstpasswort, oben die Knöpfe Als CSV exportieren und Drucken.",
                                "The dialog Passwortliste: the choice Ganze Schule (whole school), below it five accounts with name, username, group and first password, at the top the buttons Als CSV exportieren and Drucken."),
                        "caption": ("Erstpasswörter, erfundene Namen.", "First passwords, invented names."),
                    }],
                },
            ],
        },
        {
            "id": "sign-in", "eyebrow": ("Für alle", "For everyone"),
            "heading": ("Anmelden und Passwort wählen", "Sign in and choose a password"),
            "fork": True,
            "steps": [
                {
                    "id": "first", "title": ("Mit dem Erstpasswort anmelden", "Sign in with the first password"),
                    "text": (
                        "<p>Auf einem verbundenen Gerät <strong>Meine Dateien</strong> öffnen, Benutzername und Erstpasswort eingeben.</p>",
                        "<p>On a connected device open <strong>Meine Dateien</strong> (my files), enter the username and the first password.</p>"),
                    "shots": [{
                        "img": "sign-in", "src": "meine-dateien-anmelden", "crop": "window", "narrow": True,
                        "alt": ("Das Fenster Meine Dateien: Melde dich an, um deine Dateien zu holen, Felder für Benutzername und Passwort, die Knöpfe Anmelden und Ohne Anmeldung weiter.",
                                "The window Meine Dateien: sign in to get your files, fields for username and password, the buttons Anmelden and Ohne Anmeldung weiter."),
                        "caption": ("Das Fenster <em>Meine Dateien</em>.", "The window <em>Meine Dateien</em>."),
                    }],
                },
                {
                    "id": "new", "title": ("Ein eigenes Passwort wählen", "Choose a password of your own"),
                    "text": (
                        "<p>Gleich danach fragt das Fenster nach einem neuen Passwort, zweimal, mindestens 8 Zeichen.</p>",
                        "<p>Right after that the window asks for a new password, twice, at least 8 characters.</p>"),
                    "shots": [{
                        "img": "new-password", "src": "meine-dateien-neues-passwort-schueler", "crop": "window", "narrow": True,
                        "alt": ("Das Fenster Meine Dateien: Neues Passwort, zwei Felder, die Knöpfe Passwort speichern und Abbrechen.",
                                "The window Meine Dateien: Neues Passwort (new password), two fields, the buttons Passwort speichern and Abbrechen."),
                        "caption": ("<em>Neues Passwort</em>, zweimal.", "<em>Neues Passwort</em>, twice."),
                    }],
                },
                {
                    "id": "change", "title": ("Später ändern", "Change it later"),
                    "text": (
                        "<p>Im Menü neben der Uhr, beim eigenen Benutzernamen: <em>Passwort ändern</em>.</p>",
                        "<p>In the menu next to the clock, at your own username: <em>Passwort ändern</em> (change password).</p>"),
                    "shots": [{
                        "img": "password-change", "src": "meine-dateien-passwort-aendern", "crop": "window", "narrow": True,
                        "alt": ("Das Fenster Passwort ändern mit den Feldern Altes Passwort, Neues Passwort und Neues Passwort wiederholen und den Knöpfen Abbrechen und Ändern.",
                                "The window Passwort ändern with the fields Altes Passwort, Neues Passwort and Neues Passwort wiederholen and the buttons Abbrechen and Ändern."),
                        "caption": ("<em>Passwort ändern</em>.", "<em>Passwort ändern</em>."),
                    }],
                },
                {
                    "id": "appearance", "title": ("Die Darstellung wählen", "Choose the appearance"),
                    "text": (
                        "<p>Im selben Menü: <em>Darstellung</em>. Dort wählst du Hell oder Dunkel, die Akzentfarbe, den Hintergrund und das Tempo von Maus und Touchpad.</p>\n<p>Die Wahl gilt sofort und an jedem Gerät, an dem du dich anmeldest. Nach <em>Abmelden</em> oder einem Neustart gilt wieder die Einstellung der Schule.</p>",
                        "<p>In the same menu: <em>Darstellung</em> (appearance). There you choose light or dark, the accent colour, the background and the speed of mouse and touchpad.</p>\n<p>The choice applies at once and on every device where you sign in. After <em>Abmelden</em> (sign out) or a restart the school's settings apply again.</p>"),
                    "shots": [{
                        "img": "appearance", "src": "meine-dateien-darstellung", "crop": [642, 58, 636, 916], "narrow": True,
                        "alt": ("Das Fenster Darstellung: Stil mit den Vorschauen Hell und Dunkel, neun runde Akzentfarben, acht Hintergrundbilder, darunter Mausgeschwindigkeit und Touchpad-Geschwindigkeit als Schieberegler.",
                                "The window Darstellung: Stil (style) with the previews Hell and Dunkel, nine round accent colours, eight background pictures, below them mouse and touchpad speed as sliders."),
                        "caption": ("Das Fenster <em>Darstellung</em>.", "The window <em>Darstellung</em>."),
                    }],
                },
            ],
        },
        {
            "id": "forgotten", "eyebrow": ("Für Lehrer:innen", "For teachers"),
            "heading": ("Passwort vergessen", "Forgotten password"),
            "steps": [
                {
                    "id": "reset", "title": ("Passwort neu setzen", "Reset the password"),
                    "text": (
                        "<p>Als Lehrer:in in <em>Meine Dateien</em> anmelden und die App <strong>Schulserver</strong> öffnen: Sie zeigt nur die Schüler:innen, die eigenen Gruppen zuerst.</p>\n<p><em>Passwort neu setzen</em> zeigt ein neues Wort. Es gilt für eine Anmeldung, bis Mitternacht.</p>",
                        "<p>Sign in to <em>Meine Dateien</em> as a teacher and open the app <strong>Schulserver</strong>: it shows only the pupils, your own groups first.</p>\n<p><em>Passwort neu setzen</em> (reset password) shows a new word. It works for one sign-in, until midnight.</p>"),
                    "shots": [{
                        "img": "teacher-mode", "src": "app-lehrermodus", "crop": ["window", 0, 0, 900, 460],
                        "alt": ("Die App Schulserver für Lehrer:innen: eine Liste der Schüler:innen mit je einem Knopf Passwort neu setzen, davor ein Dialog mit dem neuen Passwort für eine Schülerin, gültig für eine Anmeldung bis heute Mitternacht.",
                                "The app Schulserver for teachers: a list of the pupils, each with a button Passwort neu setzen, in front of it a dialog with the new password for one pupil, valid for one sign-in until midnight today."),
                        "caption": ("Ein neues Passwort, gültig bis Mitternacht.", "A new password, valid until midnight."),
                    }],
                },
            ],
            "callout": (
                "<p>Fünf falsche Passwörter sperren ein Konto für fünf Minuten, nur auf diesem Gerät. Ein neu gesetztes Passwort hebt die Sperre sofort auf. Jedes Neusetzen wird auf dem Server protokolliert.</p>",
                "<p>Five wrong passwords block an account for five minutes, on that device only. A reset password lifts the block at once. Every reset is logged on the server.</p>"),
        },
    ],
}
