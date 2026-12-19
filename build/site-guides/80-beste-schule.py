PAGE = {
    "path": "server/beste-schule/", "order": 80,
    "nav": ("Import aus beste.schule", "Import from beste.schule"),
    "summary": ("Klassen, Lehrer:innen und Schüler:innen aus beste.schule übernehmen statt aus einer CSV-Datei.",
                "Take classes, teachers and pupils from beste.schule instead of a CSV file."),
    "title": ("Import aus beste.schule – Goldfish OS", "Import from beste.schule – Goldfish OS"),
    "description": (
        "Der Schulserver von Goldfish OS übernimmt Klassen, Lehrer:innen und Schüler:innen aus beste.schule: anmelden, Vorschau prüfen, übernehmen. Mit Anleitung für den eigenen Client.",
        "The school server of Goldfish OS takes classes, teachers and pupils from beste.schule: sign in, check the preview, apply. With the guide for a client of your own."),
    "h1": ("Import aus <em>beste.schule</em>.", "Import from <em>beste.schule</em>."),
    "lead": ("Die Konten der Schule kommen mit wenigen Klicks aus beste.schule. Nötig ist dort ein Konto mit der Rolle Schulleitung oder Admin.",
             "The school's accounts come from beste.schule with a few clicks. You need an account there with the role Schulleitung or Admin."),
    "sections": [
        {
            "id": "import", "eyebrow": ("Schritt für Schritt", "Step by step"),
            "heading": ("Importieren", "Importing"),
            "intro": ("Die Bilder zeigen eine Demo-Schule mit erfundenen Daten.", "The pictures show a demo school with invented data."),
            "steps": [
                {
                    "id": "open", "title": ("Den Import öffnen", "Open the import"),
                    "text": (
                        "<p>Auf dem Schulserver in der App <strong>Schulserver</strong>, Seite <em>Konten</em>: <em>Importieren</em>, dann oben <em>beste.schule</em> und <em>Anmelden …</em>.</p>\n<p>Zeigt der Dialog ein Feld <em>Client-ID</em>, braucht die Schule einmalig <a href=\"#client\">einen eigenen Client</a>.</p>",
                        "<p>On the school server in the app <strong>Schulserver</strong>, page <em>Konten</em>: <em>Importieren</em>, then <em>beste.schule</em> at the top and <em>Anmelden …</em> (sign in).</p>\n<p>If the dialog shows a field <em>Client-ID</em>, the school needs <a href=\"#client\">a client of its own</a>, once.</p>"),
                    "shots": [{
                        "img": "bs-sign-in", "src": "app-import-beste-anmelden", "crop": ["window", 200, 0, 790, 290],
                        "alt": ("Dialog Konten importieren mit der Auswahl CSV-Datei oder beste.schule, dem Feld Client-ID und der Zeile beste.schule, Anmeldung im Browser.",
                                "The dialog Konten importieren with the choice CSV-Datei or beste.schule, the field Client-ID and the row beste.schule, sign-in in the browser."),
                        "caption": ("Der Import wartet auf die Anmeldung im Browser.", "The import waits for the sign-in in the browser."),
                    }],
                },
                {
                    "id": "allow", "title": ("Im Browser erlauben", "Allow it in the browser"),
                    "text": (
                        "<p>Der Browser öffnet beste.schule. Anmelden; darunter darf nur <em>Lesezugriff auf die API</em> stehen. Dann <em>Erlauben</em>.</p>\n<p>Bei <em>Anmeldung erfolgreich</em> den Browser schließen.</p>",
                        "<p>The browser opens beste.schule. Sign in; below it only <em>Lesezugriff auf die API</em> (read access) may be listed. Then <em>Erlauben</em> (allow).</p>\n<p>At <em>Anmeldung erfolgreich</em> close the browser.</p>"),
                    "shots": [
                        {
                            "img": "bs-allow", "src": "5-erlauben",
                            "alt": ("Die Nachfrage von beste.schule, ob der Client auf das Konto zugreifen darf, mit Lesezugriff auf die API und den Knöpfen Erlauben und Ablehnen.",
                                    "The question of beste.schule whether the client may access the account, with read access to the API and the buttons Erlauben and Ablehnen."),
                            "caption": ("Nur <em>Lesezugriff auf die API</em>.", "Only <em>Lesezugriff auf die API</em>."),
                        },
                        {
                            "img": "bs-done", "src": "6-anmeldung-erfolgreich",
                            "alt": ("Die Antwortseite des Schulservers im Browser: Anmeldung erfolgreich. Dieses Fenster kann geschlossen werden.",
                                    "The school server's answer page in the browser: Anmeldung erfolgreich. Dieses Fenster kann geschlossen werden."),
                            "caption": ("Fertig im Browser.", "Done in the browser."),
                        },
                    ],
                },
                {
                    "id": "preview", "title": ("Vorschau prüfen, übernehmen", "Check the preview, apply"),
                    "text": (
                        "<p>Die App zeigt, wer neu ist, wer sich geändert hat und wer nicht mehr in beste.schule steht. Erst <em>Übernehmen</em> ändert etwas.</p>",
                        "<p>The app shows who is new, who changed and who is no longer in beste.schule. Only <em>Übernehmen</em> (apply) changes anything.</p>"),
                    "shots": [{
                        "img": "bs-preview", "src": "app-import-beste-vorschau", "crop": ["window", 200, 0, 790, 740],
                        "alt": ("Die Vorschau des Imports: die Demoschule mit der Zahl ihrer Schüler:innen, Lehrer:innen, Klassen und Gruppen, darunter zwölf neue Konten mit Rolle und Klasse.",
                                "The import's preview: the demo school with the number of its pupils, teachers, classes and groups, below it twelve new accounts with role and class."),
                        "caption": ("Die Vorschau: zwölf neue Konten.", "The preview: twelve new accounts."),
                    }],
                },
                {
                    "id": "again", "title": ("Später noch einmal importieren", "Import again later"),
                    "text": (
                        "<p>Personen und Gruppen erkennt der Server an ihrer Nummer in beste.schule: Wer umbenannt wurde, behält Konto und Dateien; eine umbenannte Klasse behält ihren Ordner.</p>\n<p>Für Konten, die fehlen, unten wählen: <em>behalten</em>, <em>sperren</em> oder <em>löschen</em>.</p>",
                        "<p>The server recognises persons and groups by their number in beste.schule: whoever was renamed keeps account and files; a renamed class keeps its folder.</p>\n<p>For accounts that are missing choose at the bottom: <em>behalten</em> (keep), <em>sperren</em> (lock) or <em>löschen</em> (delete).</p>"),
                    "shots": [{
                        "img": "bs-next-year", "src": "app-import-beste-umbenannt", "crop": ["window", 200, 0, 790, 740],
                        "alt": ("Die Vorschau eines späteren Imports: die Klasse 5c mit dem Vermerk Name 5b → 5c, ein Konto mit geändertem Namen und ein Konto, das nicht mehr in der Quelle steht.",
                                "The preview of a later import: the class 5c with the note Name 5b → 5c, an account with a changed name and an account that is no longer in the source."),
                        "caption": ("Umbenannt in beste.schule, umbenannt auf dem Server.", "Renamed in beste.schule, renamed on the server."),
                    }],
                },
                {
                    "id": "next-year", "title": ("Im neuen Schuljahr aufräumen", "Tidy up in the new school year"),
                    "text": (
                        "<p>In beste.schule sind im neuen Schuljahr alle Gruppen neu. Die alten stehen mit der Größe ihres Ordners in der Liste, <em>löschen</em> ist vorgewählt; das schafft Platz. Die Ordner bleiben noch 30 Tage auf dem Server.</p>\n<p>Eine Gruppe auf <em>behalten</em> bleibt; gibt es ihren Namen neu, heißt sie danach zum Beispiel <em>5a alt</em>.</p>",
                        "<p>In beste.schule all groups are new in a new school year. The old ones are listed with the size of their folders, <em>löschen</em> (delete) is chosen; that frees space. The folders stay on the server for another 30 days.</p>\n<p>A group set to <em>behalten</em> (keep) stays; if a new group has its name, it is then called <em>5a alt</em>, for example.</p>"),
                    "shots": [{
                        "img": "bs-old-groups", "src": "app-import-beste-neues-jahr-unten", "crop": ["window", 293, 0, 790, 720],
                        "alt": ("Die Liste der Gruppen, die nicht mehr in der Quelle sind: oben Alle, darunter jede alte Gruppe mit Art und Ordnergröße und der Auswahl löschen.",
                                "The list of the groups that are no longer in the source: Alle at the top, below it every old group with its kind and folder size and the choice löschen."),
                        "caption": ("Alte Gruppen: löschen ist vorgewählt.", "Old groups: delete is chosen."),
                    }],
                },
            ],
        },
        {
            "id": "what", "eyebrow": ("Gut zu wissen", "Good to know"),
            "heading": ("Was übernommen wird", "What is taken over"),
            "fork": True,
            "cards": [
                {
                    "title": ("Übernommen", "Taken over"),
                    "text": ("<p>Vorname, Nachname und Gruppen der Schüler:innen und Lehrer:innen. Die Stammklasse wird die Klasse, jede Gruppe bekommt ihren Ordner.</p>",
                             "<p>First name, last name and groups of pupils and teachers. The main class becomes the class, every group gets its folder.</p>"),
                },
                {
                    "title": ("Nicht übernommen", "Not taken over"),
                    "text": ("<p>Telefonnummern, E-Mail-Adressen, Geburtstage und Vermerke. Der Server verwirft sie sofort und speichert sie nie.</p>",
                             "<p>Phone numbers, e-mail addresses, birthdays and tags. The server drops them at once and never stores them.</p>"),
                },
                {
                    "title": ("Der Zugang", "The access"),
                    "text": ("<p>Der Server liest nur und merkt sich den Zugang nicht. Zurücknehmen in beste.schule: <em>Benutzerkonto</em>, <em>API</em>, <em>Autorisierte Anwendungen</em>.</p>",
                             "<p>The server only reads and does not keep the access. To withdraw it in beste.schule: <em>Benutzerkonto</em>, <em>API</em>, <em>Autorisierte Anwendungen</em>.</p>"),
                },
            ],
            "callout": (
                "<p>Ein gewöhnliches Lehrerkonto sieht nur seine eigenen Klassen. Die App lehnt es ab, weil der Import sonst alle anderen für abgegangen hielte.</p>",
                "<p>An ordinary teacher account sees only its own classes. The app refuses it, because the import would otherwise treat everyone else as gone.</p>"),
        },
        {
            "id": "client", "eyebrow": ("Nur wenn die App nach einer Client-ID fragt", "Only if the app asks for a Client-ID"),
            "heading": ("Einen eigenen Client anlegen, einmal", "Create a client of your own, once"),
            "steps": [
                {
                    "id": "account", "title": ("Benutzerkonto öffnen", "Open the user account"),
                    "text": ("<p>In beste.schule oben rechts auf den eigenen Namen klicken, dann <em>Benutzerkonto</em>.</p>",
                             "<p>In beste.schule click your name at the top right, then <em>Benutzerkonto</em>.</p>"),
                    "shots": [{
                        "img": "bs-account", "src": "1-benutzerkonto", "narrow": True,
                        "alt": ("Das Benutzermenü von beste.schule mit dem Eintrag Benutzerkonto.", "The user menu of beste.schule with the entry Benutzerkonto."),
                        "caption": ("Das Benutzermenü.", "The user menu."),
                    }],
                },
                {
                    "id": "api", "title": ("Neuen Client erstellen", "Create a new client"),
                    "text": ("<p>Links <em>API</em> wählen, unter <em>OAuth-Clients</em> auf <em>Neuen Client erstellen</em> klicken.</p>",
                             "<p>Choose <em>API</em> on the left, under <em>OAuth-Clients</em> click <em>Neuen Client erstellen</em>.</p>"),
                    "shots": [{
                        "img": "bs-api", "src": "2-api",
                        "alt": ("Die Seite API von beste.schule mit dem Abschnitt OAuth-Clients und dem Knopf Neuen Client erstellen.", "The page API of beste.schule with the part OAuth-Clients and the button Neuen Client erstellen."),
                        "caption": ("Die Seite <em>API</em>.", "The page <em>API</em>."),
                    }],
                },
                {
                    "id": "fill", "title": ("Ausfüllen", "Fill it in"),
                    "text": (
                        "<ul>\n  <li>Name: zum Beispiel <code>Goldfish OS Schulserver</code></li>\n  <li>Redirect URL: <code>http://127.0.0.1/callback</code>, genau so, ohne Portnummer</li>\n  <li><em>Proof Key for Code Exchange verwenden</em> ankreuzen</li>\n</ul>",
                        "<ul>\n  <li>Name: for example <code>Goldfish OS Schulserver</code></li>\n  <li>Redirect URL: <code>http://127.0.0.1/callback</code>, exactly like this, without a port number</li>\n  <li>Tick <em>Proof Key for Code Exchange verwenden</em></li>\n</ul>"),
                    "shots": [{
                        "img": "bs-create", "src": "3-client-erstellen",
                        "alt": ("Das Formular Client erstellen mit Name, Redirect URL und dem Haken bei Proof Key for Code Exchange verwenden.", "The form to create the client with name, redirect URL and the tick at Proof Key for Code Exchange verwenden."),
                        "caption": ("Der neue Client.", "The new client."),
                    }],
                },
                {
                    "id": "id", "title": ("Die Client-ID eintragen", "Enter the Client-ID"),
                    "text": ("<p><em>Erstellen</em> klicken und die Zahl aus der Spalte <em>Client-ID</em> in das Feld der App eintragen. Sie ist kein Geheimnis; die App merkt sie sich.</p>",
                             "<p>Click <em>Erstellen</em> and enter the number from the column <em>Client-ID</em> into the app's field. It is not a secret; the app keeps it.</p>"),
                    "shots": [{
                        "img": "bs-client-id", "src": "4-client-id",
                        "alt": ("Der neue Client in der Liste der OAuth-Clients mit seiner Client-ID.", "The new client in the list of OAuth clients with its Client-ID."),
                        "caption": ("Die <em>Client-ID</em> in der Liste.", "The <em>Client-ID</em> in the list."),
                    }],
                },
            ],
            "callout": (
                "<p>Kein <em>Personal Access Token</em> derselben Seite verwenden: Es erlaubt Lesen und Schreiben und gilt lange.</p>",
                "<p>Do not use a <em>Personal Access Token</em> of the same page: it allows reading and writing and is valid for a long time.</p>"),
        },
    ],
}
