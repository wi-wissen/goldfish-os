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
    "lead": (
        "Der Schulserver führt die Konten der Schule. Mit ihrem Konto melden sich Schüler:innen und Lehrer:innen an jedem Gerät in Meine Dateien an.",
        "The school server keeps the school's accounts. With their account pupils and teachers sign in to My files on any device."),
    "sections": [
        {
            "id": "admin", "eyebrow": ("Für Admins", "For admins"),
            "heading": ("Konten anlegen", "Create the accounts"),
            "steps": [
                {
                    "id": "import", "title": ("Eine Liste importieren", "Import a list"),
                    "text": (
                        "<p>In der App <strong>Schulserver</strong> die Seite <em>Konten</em> öffnen. Auf <em>Importieren</em> klicken und eine CSV-Datei wählen. Die Datei braucht die Spalten <code>vorname</code>, <code>nachname</code> und <code>rolle</code>. Die Spalten <code>klasse</code> und <code>gruppen</code> sind freiwillig.</p>\n<p>Die Vorschau zeigt, wer neu ist und was sich ändert. Erst <em>Übernehmen</em> legt die Konten an.</p>",
                        "<p>In the app <strong>School server</strong> (Schulserver) open the page <em>Konten</em> (accounts). Click <em>Importieren</em> and choose a CSV file. The file needs the columns <code>vorname</code>, <code>nachname</code> and <code>rolle</code>. The columns <code>klasse</code> and <code>gruppen</code> are optional.</p>\n<p>The preview shows who is new and what changes. Only <em>Apply</em> (Übernehmen) creates the accounts.</p>"),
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
                        "<p>Die Seite <em>Konten</em> zeigt alle Konten mit Benutzername, Rolle und Gruppen. <em>Konto anlegen</em> legt ein einzelnes Konto an.</p>\n<p>Fehlt ein Konto beim nächsten Import, wählt der Admin in der Vorschau: behalten, sperren oder löschen.</p>",
                        "<p>The page <em>Konten</em> shows all accounts with username, role and groups. <em>Konto anlegen</em> creates a single account.</p>\n<p>If an account is missing from the next import, the admin chooses in the preview: keep, lock or delete.</p>"),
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
                        "<p>Auf <em>Passwortliste</em> klicken. Die Liste zeigt die Erstpasswörter der ganzen Schule oder einer Klasse. Sie lässt sich drucken oder als CSV-Datei speichern.</p>\n<p>Ein Erstpasswort ist ein deutsches Wort. Es gilt für genau eine Anmeldung.</p>",
                        "<p>Click <em>Passwortliste</em>. The list shows the first passwords of the whole school or of one class. You can print it or save it as a CSV file.</p>\n<p>A first password is one German word. It works for exactly one sign-in.</p>"),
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
                        "<p>Auf einem verbundenen Gerät <strong>Meine Dateien</strong> öffnen. Benutzername und Erstpasswort eingeben und auf <em>Anmelden</em> klicken.</p>",
                        "<p>On a connected device open <strong>My files</strong> (Meine Dateien). Enter the username and the first password and click <em>Sign in</em> (Anmelden).</p>"),
                    "shots": [{
                        "img": "sign-in", "src": "meine-dateien-anmelden", "crop": "window", "narrow": True,
                        "alt": ("Das Fenster Meine Dateien: Melde dich an, um deine Dateien zu holen, Felder für Benutzername und Passwort, die Knöpfe Anmelden und Ohne Anmeldung weiter.",
                                "The window Meine Dateien: sign in to get your files, fields for username and password, the buttons Anmelden and Ohne Anmeldung weiter."),
                        "caption": ("Das Fenster <em>Meine Dateien</em>.", "The window <em>My files</em>."),
                    }],
                },
                {
                    "id": "new", "title": ("Ein eigenes Passwort wählen", "Choose a password of your own"),
                    "text": (
                        "<p>Danach fragt das Fenster nach einem neuen Passwort. Es braucht mindestens 8 Zeichen und wird zweimal eingegeben.</p>",
                        "<p>After that the window asks for a new password. It needs at least 8 characters and is entered twice.</p>"),
                    "shots": [{
                        "img": "new-password", "src": "meine-dateien-neues-passwort-schueler", "crop": "window", "narrow": True,
                        "alt": ("Das Fenster Meine Dateien: Neues Passwort, zwei Felder, die Knöpfe Passwort speichern und Abbrechen.",
                                "The window Meine Dateien: Neues Passwort (new password), two fields, the buttons Passwort speichern and Abbrechen."),
                        "caption": ("<em>Neues Passwort</em>, zweimal.", "<em>New password</em> (Neues Passwort), twice."),
                    }],
                },
                {
                    "id": "change", "title": ("Später ändern", "Change it later"),
                    "text": (
                        "<p>Neben der Uhr auf den eigenen Benutzernamen klicken, dann auf <em>Passwort ändern</em>.</p>",
                        "<p>Click your username next to the clock, then <em>Change password</em> (Passwort ändern).</p>"),
                    "shots": [{
                        "img": "password-change", "src": "meine-dateien-passwort-aendern", "crop": "window", "narrow": True,
                        "alt": ("Das Fenster Passwort ändern mit den Feldern Altes Passwort, Neues Passwort und Neues Passwort wiederholen und den Knöpfen Abbrechen und Ändern.",
                                "The window Passwort ändern with the fields Altes Passwort, Neues Passwort and Neues Passwort wiederholen and the buttons Abbrechen and Ändern."),
                        "caption": ("<em>Passwort ändern</em>.", "<em>Change password</em>."),
                    }],
                },
                {
                    "id": "appearance", "title": ("Die Darstellung wählen", "Choose the appearance"),
                    "text": (
                        "<p>Im selben Menü: <em>Darstellung</em>. Dort wählst du Hell oder Dunkel, die Akzentfarbe, den Hintergrund, das Tempo von Maus und Touchpad und die Anordnung: Taskleiste oder Dock.</p>\n<p>Die Wahl gilt sofort und an jedem Gerät, an dem du dich anmeldest. Nach <em>Abmelden</em> oder einem Neustart gilt wieder die Einstellung des Geräts.</p>\n<p>Die Wahl liegt als Datei <code>.goldfish.json</code> in deinem eigenen Ordner. Sie wird mit deinen Dateien gesichert. Ist der Server voll, gilt eine Änderung nur bis zum Abmelden.</p>",
                        "<p>In the same menu: <em>Darstellung</em> (appearance). There you choose light or dark, the accent colour, the background, the speed of mouse and touchpad and the layout: Taskleiste (taskbar) or Dock.</p>\n<p>The choice applies at once and on every device where you sign in. After <em>Abmelden</em> (sign out) or a restart the device's settings apply again.</p>\n<p>The choice is kept as the file <code>.goldfish.json</code> in your own folder. It is backed up with your files. When the server is full, a change only lasts until you sign out.</p>"),
                    "shots": [{
                        "img": "appearance", "src": "darstellung-fenster", "crop": [642, 18, 636, 996], "narrow": True,
                        "alt": ("Das Fenster Darstellung im hellen Stil: Stil mit den Vorschauen Hell und Dunkel, Anordnung mit Taskleiste und Dock, neun runde Akzentfarben und acht Hintergrundbilder; darunter, zum Scrollen, die Geschwindigkeit von Maus und Touchpad.",
                                "The window Darstellung in the light style: Stil (style) with the previews Hell and Dunkel, Anordnung (layout) with Taskleiste and Dock, nine round accent colours and eight background pictures; below them, by scrolling, the speed of mouse and touchpad."),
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
                        "<p>Als Lehrer:in in <em>Meine Dateien</em> anmelden und die App <strong>Schulserver</strong> öffnen. Sie zeigt nur die Schüler:innen, die eigenen Gruppen zuerst.</p>\n<p>Neben dem Namen auf <em>Passwort neu setzen</em> klicken. Die App zeigt ein neues Passwort. Es gilt für eine Anmeldung und nur bis Mitternacht.</p>",
                        "<p>Sign in to <em>My files</em> as a teacher and open the app <strong>School server</strong>. It shows only the pupils, your own groups first.</p>\n<p>Click <em>Passwort neu setzen</em> (reset password) next to the name. The app shows a new password. It works for one sign-in and only until midnight.</p>"),
                    "shots": [{
                        "img": "teacher-mode", "src": "app-lehrermodus", "crop": ["window", 0, 0, 900, 460],
                        "alt": ("Die App Schulserver für Lehrer:innen: eine Liste der Schüler:innen mit je einem Knopf Passwort neu setzen, davor ein Dialog mit dem neuen Passwort für eine Schülerin, gültig für eine Anmeldung bis heute Mitternacht.",
                                "The app Schulserver for teachers: a list of the pupils, each with a button Passwort neu setzen, in front of it a dialog with the new password for one pupil, valid for one sign-in until midnight today."),
                        "caption": ("Ein neues Passwort, gültig bis Mitternacht.", "A new password, valid until midnight."),
                    }],
                },
            ],
            "callout": (
                "<p>Nach fünf falschen Passwörtern ist das Konto auf diesem Gerät fünf Minuten gesperrt, nach 20 falschen Anmeldungen mit beliebigen Namen das ganze Gerät. Ein neu gesetztes Passwort hebt die Sperre sofort auf. Der Schulserver protokolliert jedes Neusetzen.</p>",
                "<p>After five wrong passwords the account is blocked on that device for five minutes, after 20 wrong sign-ins with any names the whole device. A reset password lifts the block at once. The school server logs every reset.</p>"),
        },
    ],
}
