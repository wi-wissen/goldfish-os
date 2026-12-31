PAGE = {
    "path": "classroom/", "order": 5, "group": "classroom", "images": "img/classroom/",
    "nav": ("Klassenraum", "Classroom management"),
    "summary": (
        "Die App Klassenraum: Kacheln, Ansehen, Sperren, Zeigen, Meldungen und Gerätesteuerung.",
        "The app Classroom: tiles, viewing, locking, showing, signs and device control."),
    "title": ("Klassenraum – Goldfish OS", "Classroom management – Goldfish OS"),
    "description": (
        "Die App Klassenraum von Goldfish OS: Lehrer:innen sehen die Bildschirme eines Raums, sperren Bildschirme, Internet, Netzlaufwerke, LocalSend, USB-Sticks und Mediengeräte, schalten einen Webfilter ein, zeigen den eigenen Bildschirm, sehen Meldungen und schalten Geräte ein und aus.",
        "The app Classroom of Goldfish OS: teachers see the screens of a room, lock screens, internet, network drives, LocalSend, USB sticks and media devices, turn on a web filter, show their own screen, see signs and switch devices on and off."),
    "h1": ("Der <em>Klassenraum</em>.", "The <em>classroom</em> app."),
    "lead": (
        "Die App zeigt jedes Gerät des Raums als Kachel. Die Leiste daneben gilt für alle Geräte. Schüler:innen sehen auf ihrem Gerät, was gerade gilt.",
        "The app shows every device of the room as a tile. The pane next to the tiles applies to all devices. Pupils see on their device what is in force."),
    "sections": [
        {
            "id": "open", "eyebrow": ("Öffnen", "Opening"),
            "heading": ("Klassenraum öffnen", "Open Classroom"),
            "intro": (
                "Jedes Gerät mit dem <a href=\"{home}config/classroom/\">Schulschlüssel</a> hat die App <strong>Klassenraum</strong>. Sie steht im Startmenü unter <em>Alle Apps</em>.",
                "Every device with the <a href=\"{home}config/classroom/\">school key</a> has the app <strong>Classroom</strong> (Klassenraum). It is in the start menu under <em>All Apps</em> (Alle Apps)."),
            "steps": [
                {
                    "id": "teacher-pc", "title": ("Am Lehrerrechner", "At the teacher PC"),
                    "text": (
                        "<p>Die App öffnet sich ohne Passwort. Der Lehrerrechner selbst hat keine Kachel. Unten steht, wie ein Gerät zum <a href=\"#teacher\">Lehrerrechner</a> wird.</p>",
                        "<p>The app opens without a password. The teacher PC itself has no tile. Below you find how a device becomes the <a href=\"#teacher\">teacher PC</a>.</p>"),
                    "shots": [{
                        "img": "app-overview", "src": "classroom-sidebar", "crop": "window",
                        "alt": ("Die App Klassenraum: links die Kacheln der Geräte r12-02 und r12-03, rechts die Leiste Alle Geräte.",
                                "The app Classroom: at the left the tiles of the devices r12-02 and r12-03, at the right the pane Alle Geräte."),
                        "caption": ("<em>Klassenraum</em> mit zwei Geräten im Raum r12.", "<em>Classroom</em> with two devices in room r12."),
                    }],
                },
                {
                    "id": "admin", "title": ("An jedem anderen Gerät", "At any other device"),
                    "tag": ("Admin-Passwort", "Admin password"),
                    "text": (
                        "<p>Die App fragt nach dem Admin-Passwort. Mit dem richtigen Passwort öffnet sich die Raumübersicht. Das Gerät merkt sich das Passwort nicht und fragt bei jedem Öffnen wieder.</p>",
                        "<p>The app asks for the admin password. The right password opens the room overview. The device does not remember the password and asks again every time.</p>"),
                    "shots": [{
                        "img": "open-admin", "src": "klassenraum-passwort", "crop": [502, 336, 620, 480], "narrow": True,
                        "alt": ("Die App Klassenraum: Gesperrt, die Raumübersicht braucht auf diesem Gerät das Admin-Passwort, mit einem Feld für das Passwort und dem Knopf Öffnen.",
                                "The app Classroom: Gesperrt (locked), the room overview needs the admin password on this device, with a field for the password and the button Öffnen (open)."),
                        "caption": ("Die App fragt nach dem Admin-Passwort.", "The app asks for the admin password."),
                    }],
                },
                {
                    "id": "signed-in", "title": ("Angemeldet als Lehrer:in", "Signed in as a teacher"),
                    "tag": ("Mit Schulserver", "With a school server"),
                    "text": (
                        "<p>Als Lehrer:in in <strong>Meine Dateien</strong> anmelden. Danach öffnet sich die App ohne Admin-Passwort. Das gilt bis zur Abmeldung, längstens bis Mitternacht. Schüler:innen können die App nie öffnen.</p>\n<p>Die Einrichtung steht unter <a href=\"{server}classroom/\">Klassenraum mit Anmeldung</a>.</p>",
                        "<p>Sign in to <strong>My files</strong> (Meine Dateien) as a teacher. After that the app opens without the admin password. This lasts until sign-out, at most until midnight. Pupils can never open the app.</p>\n<p>The setup is described under <a href=\"{server}classroom/\">Classroom by sign-in</a>.</p>"),
                    "shots": [{
                        "img": "open-signed-in", "src": "klassenraum-lehrerin", "crop": "window",
                        "alt": ("Die App Klassenraum, geöffnet mit der Anmeldung einer Lehrerin: links die Kacheln der Geräte r12-01 und r12-03, rechts die Leiste Alle Geräte.",
                                "The app Classroom, opened by a teacher's sign-in: at the left the tiles of the devices r12-01 and r12-03, at the right the pane Alle Geräte."),
                        "caption": ("Geöffnet mit der Anmeldung.", "Opened by sign-in."),
                    }],
                },
            ],
        },
        {
            "id": "tiles", "eyebrow": ("Übersicht", "Overview"),
            "heading": ("Die Kacheln", "The tiles"),
            "steps": [
                {
                    "id": "tile", "title": ("Eine Kachel pro Gerät", "One tile per device"),
                    "text": (
                        "<p>Jede Kachel zeigt ein kleines Bild des Bildschirms und den Platz. Der Platz ist die Nummer im Gerätenamen. Die Kachel nennt auch, wer in <em>Meine Dateien</em> angemeldet ist. Die Kacheln sind nach Platz sortiert.</p>\n<p>Ein Schloss oder ein Symbol zeigt, was gesperrt ist. Eine Meldung steht mit ihrer Nummer auf der Kachel.</p>\n<p>Fehlt das Bild, nennt die Kachel den Grund: ausgeschaltet oder nicht im Netzwerk, Bildschirm aus, keine Sitzung. Wird ein Gerät bei offener App eingeschaltet oder neu gestartet, steht auf der Kachel <em>Neu</em> oder <em>Neu gestartet</em>.</p>",
                        "<p>Every tile shows a small picture of the screen and the seat. The seat is the number in the device name. The tile also names who is signed in to <em>My files</em>. The tiles are sorted by seat.</p>\n<p>A lock or a symbol shows what is blocked. A sign is on the tile with its number.</p>\n<p>If the picture is missing, the tile names the reason: switched off or not in the network, screen off, no session. If a device is switched on or restarted while the app is open, the tile says <em>New</em> (Neu) or <em>Restarted</em> (Neu gestartet).</p>"),
                },
                {
                    "id": "tile-menu", "title": ("Das Menü einer Kachel", "A tile's menu"),
                    "text": (
                        "<p>Auf die drei Punkte klicken oder mit der rechten Maustaste auf die Kachel. Das Menü gilt nur für dieses Gerät. Es hat dieselben Aktionen wie die Leiste <em>Alle Geräte</em>, dazu <em>Ansehen</em>, <em>Steuern</em> und <em>Meldung entfernen</em>.</p>",
                        "<p>Click the three dots, or right-click the tile. The menu is for this device only. It has the same actions as the pane <em>All devices</em> (Alle Geräte), plus <em>View</em> (Ansehen), <em>Control</em> (Steuern) and <em>Remove sign</em> (Meldung entfernen).</p>"),
                    "shots": [{
                        "img": "tile-menu", "src": "classroom-tile-menu", "crop": [322, 128, 1276, 900],
                        "alt": ("Das Menü der Kachel r12-02: Ansehen, Steuern, Sperren, Entsperren, Internet gesperrt, Webfilter, Netzlaufwerke gesperrt, LocalSend gesperrt, USB-Sticks gesperrt, Mediengeräte gesperrt, Bildschirm zeigen, Im Fenster zeigen, Meldung entfernen, Einschalten, Neu starten, Ausschalten.",
                                "The menu of the tile r12-02: Ansehen, Steuern, Sperren, Entsperren, Internet gesperrt, Webfilter, Netzlaufwerke gesperrt, LocalSend gesperrt, USB-Sticks gesperrt, Mediengeräte gesperrt, Bildschirm zeigen, Im Fenster zeigen, Meldung entfernen, Einschalten, Neu starten, Ausschalten."),
                        "caption": ("Das Menü einer Kachel.", "A tile's menu."),
                    }],
                },
                {
                    "id": "room", "title": ("Raum und Anordnung", "Room and arrangement"),
                    "text": (
                        "<p>Oben steht der Raum, zum Beispiel <em>Raum r12</em>. Die App öffnet den Raum des eigenen Geräts. Zur Auswahl stehen die Räume aus <a href=\"{home}config/rooms/\"><code>rooms.json</code></a> und jeder Raum, den die App im Netzwerk findet.</p>\n<p>Mit <em>Anordnen</em> lassen sich die Kacheln so ziehen, wie die Plätze im Raum stehen. Leere Felder sind Gänge. <em>Nach Platznummer</em> verwirft die Anordnung.</p>",
                        "<p>The room is at the top, for example <em>Room r12</em> (Raum r12). The app opens the room of its own device. You can choose from the rooms of <a href=\"{home}config/rooms/\"><code>rooms.json</code></a> and every room the app finds in the network.</p>\n<p>With <em>Arrange</em> (Anordnen) you drag the tiles to where the seats are in the room. Empty cells are aisles. <em>By seat number</em> (Nach Platznummer) discards the arrangement.</p>"),
                },
                {
                    "id": "view", "title": ("Ansehen", "View"),
                    "text": (
                        "<p>Auf eine Kachel klicken. Die große Ansicht zeigt den ganzen Bildschirm des Geräts, scharf genug zum Lesen.</p>\n<p>Oben stehen <em>Ansehen</em> und <em>Steuern</em>, die Pfeile zum vorigen und nächsten Platz, der Knopf <em>Sperren</em> für dieses Gerät und das Menü mit den übrigen Aktionen. Der Pfeil zurück führt zur Übersicht.</p>\n<p>Mit <em>Steuern</em> bedient der Lehrerrechner Maus und Tastatur des Geräts. Das geht nur, solange das Gerät nicht gesperrt ist.</p>",
                        "<p>Click a tile. The large view shows the whole screen of the device, sharp enough to read.</p>\n<p>At the top are <em>View</em> and <em>Control</em>, the arrows to the previous and next seat, the button <em>Lock</em> (Sperren) for this device and the menu with the other actions. The back arrow returns to the overview.</p>\n<p>With <em>Control</em> the teacher PC works the device's mouse and keyboard. This works only while the device is not locked.</p>"),
                    "shots": [{
                        "img": "view", "src": "classroom-view", "crop": [322, 88, 1276, 856],
                        "alt": ("Die große Ansicht des Geräts r12-02: oben Ansehen und Steuern, Pfeile und der Knopf Sperren, darunter der Bildschirm des Geräts mit dem Text Der Wasserkreislauf in Marmota Office.",
                                "The large view of the device r12-02: at the top Ansehen and Steuern, arrows and the button Sperren, below it the device's screen with the text Der Wasserkreislauf (the water cycle) in Marmota Office."),
                        "caption": ("Die große Ansicht.", "The large view."),
                    }],
                },
            ],
        },
        {
            "id": "all", "eyebrow": ("Alle Geräte", "All devices"),
            "heading": ("Die Leiste <em>Alle Geräte</em>", "The pane <em>All devices</em>"),
            "intro": (
                "Die Leiste steht rechts neben den Kacheln. Sie gilt für alle Geräte des Raums. Wie das Zeigen geht, steht unter <a href=\"{classroom}show/\">Bildschirm zeigen</a>.",
                "The pane is at the right of the tiles. It applies to all devices of the room. How showing works is under <a href=\"{classroom}show/\">Showing the screen</a>."),
            "steps": [
                {
                    "id": "lock", "title": ("Sperren", "Lock"),
                    "text": (
                        "<p>Jeder Schalter wirkt auf allen Geräten:</p>\n<ul>\n<li><strong>Bildschirme</strong>: Der Bildschirm wird dunkel, Tastatur und Maus reagieren nicht. Die Programme laufen weiter.</li>\n<li><strong>Internet</strong>: Die Geräte erreichen nur noch das Netzwerk der Schule. Drucken, Netzlaufwerke und Klassenraum funktionieren weiter.</li>\n<li><strong>Webfilter</strong>: Firefox sperrt KI-Dienste, Spiele und eigene Seiten. Mehr unter <a href=\"#webfilter\">Webfilter</a>.</li>\n<li><strong>Netzlaufwerke</strong>: Die Laufwerke aus <em>Meine Dateien</em> werden getrennt. Eine Anmeldung wird abgelehnt.</li>\n<li><strong>LocalSend</strong>: LocalSend wird beendet und überträgt keine Dateien mehr, weder zwischen den Geräten noch von Handys im selben WLAN.</li>\n<li><strong>USB-Sticks</strong>: USB-Sticks, externe Festplatten und SD-Karten werden geschlossen und lassen sich nicht öffnen.</li>\n<li><strong>Mediengeräte</strong>: Handys, Kameras und Player werden getrennt. Webcam, Mikrofon, Headset, Tastatur und Maus funktionieren weiter.</li>\n</ul>\n<p>Eine Sperre gilt, bis der Schalter ausgeschaltet wird oder das Gerät neu startet. Sie gilt auch für Geräte, die wieder ins Netzwerk kommen. Sind nicht alle Geräte gesperrt, steht neben dem Schalter die Zahl, zum Beispiel <em>1 von 2</em>.</p>",
                        "<p>Every switch acts on all devices:</p>\n<ul>\n<li><strong>Screens</strong> (Bildschirme): the screen goes dark, keyboard and mouse do not respond. The programs keep running.</li>\n<li><strong>Internet</strong>: the devices reach only the school's network. Printing, network drives and the classroom management keep working.</li>\n<li><strong>Web filter</strong> (Webfilter): Firefox blocks AI services, games and your own list of websites. More under <a href=\"#webfilter\">Web filter</a>.</li>\n<li><strong>Network drives</strong> (Netzlaufwerke): the drives of <em>My files</em> are disconnected. A sign-in is refused.</li>\n<li><strong>LocalSend</strong>: LocalSend is closed and transfers no more files, neither between the devices nor from phones in the same Wi-Fi.</li>\n<li><strong>USB sticks</strong> (USB-Sticks): USB sticks, external disks and SD cards are closed and cannot be opened.</li>\n<li><strong>Media devices</strong> (Mediengeräte): phones, cameras and players are disconnected. Webcam, microphone, headset, keyboard and mouse keep working.</li>\n</ul>\n<p>A block lasts until the switch is turned off or the device restarts. It also applies to devices that come back into the network. If not all devices are blocked, the number is next to the switch, for example <em>1 of 2</em> (1 von 2).</p>"),
                    "shots": [{
                        "img": "pane-lock", "src": "classroom-mixed", "crop": "window",
                        "alt": ("Die Leiste Alle Geräte: Der Schalter USB-Sticks ist an, daneben 1 von 2. Eine der beiden Kacheln trägt das Symbol für gesperrte USB-Sticks.",
                                "The pane Alle Geräte: the switch USB-Sticks is on, beside it 1 von 2. One of the two tiles carries the symbol for blocked USB sticks."),
                        "caption": ("<em>USB-Sticks</em> gesperrt, für ein Gerät von zwei.", "<em>USB sticks</em> blocked, for one device of two."),
                    }],
                },
                {
                    "id": "webfilter", "title": ("Webfilter", "Web filter"),
                    "text": (
                        "<p>Das Zahnrad neben dem Schalter öffnet die Einstellungen:</p>\n<ul>\n<li><strong>Seiten sperren</strong>: KI, Spiele und weitere Seiten sind gesperrt, alles andere bleibt offen. Bei <em>KI</em> zeigt auch die Suche keine KI-Antworten.</li>\n<li><strong>Nur bestimmte Seiten erlauben</strong>: Nur die Seiten der Liste öffnen sich, zum Beispiel <code>wikipedia.org</code>.</li>\n</ul>\n<p>Die App merkt sich die Einstellungen. Der Filter selbst ist aus, bis ihn jemand einschaltet, und nach einem Neustart des Geräts wieder aus.</p>\n<p>Solange er an ist, laufen auf den Geräten nur die Programme der Schule. Mitgebrachte Browser starten nicht. Wird Firefox ohne Filter gestartet, schließt ihn das Gerät und Klassenraum meldet es.</p>\n<p>Welche Seiten zu KI und Spielen gehören, steht auf der <a href=\"https://classroom-webfilter.wi7.net/\">Seite der Erweiterung</a>.</p>\n<p>Die Entwicklerwerkzeuge von Firefox bleiben für den Unterricht nutzbar. Wer sich damit gut auskennt, kann den Filter für eine Weile anhalten. Für Prüfungen besser den Schalter <em>Internet</em> nutzen.</p>",
                        "<p>The gear beside the switch opens the settings:</p>\n<ul>\n<li><strong>Block websites</strong> (Seiten sperren): AI, games and further websites are blocked, everything else stays open. With <em>AI</em> (KI) the web search shows no AI answers either.</li>\n<li><strong>Allow only certain websites</strong> (Nur bestimmte Seiten erlauben): only the websites of the list open, for example <code>wikipedia.org</code>.</li>\n</ul>\n<p>The app remembers the settings. The filter itself is off until someone turns it on, and off again after the device restarts.</p>\n<p>While it is on, only the school's programs run on the devices. Browsers that pupils bring along do not start. If Firefox is started without the filter, the device closes it and Classroom says so.</p>\n<p>Which websites count as AI and games is on the <a href=\"https://classroom-webfilter.wi7.net/\">page of the extension</a>.</p>\n<p>Firefox's developer tools stay usable for lessons. Someone who knows them well can stop the filter for a while. For exams, better use the switch <em>Internet</em>.</p>"),
                    "shots": [{
                        "img": "webfilter", "src": "classroom-webfilter", "crop": [716, 152, 488, 728], "narrow": True,
                        "alt": ("Die Einstellungen des Webfilters: Seiten sperren ist gewählt, KI und Spiele sind an, darunter weitere gesperrte Seiten mit example.org.",
                                "The settings of the web filter: Seiten sperren (block websites) is chosen, KI (AI) and Spiele (games) are on, below them further blocked websites with example.org."),
                        "caption": ("Die Einstellungen des Webfilters.", "The settings of the web filter."),
                    }],
                },
                {
                    "id": "signs", "title": ("Meldungen", "Signs"),
                    "text": (
                        "<p>Schüler:innen melden sich mit einem von sieben Zeichen: Frage, Daumen hoch, Daumen runter, Fertig, Pause, Bitte langsamer, Bitte schneller.</p>\n<p>Die Kachel zeigt das Zeichen und die Reihenfolge der Meldungen: <em>1.</em>, <em>2.</em> … Ein Klick auf das Zeichen entfernt die Meldung. <strong>Alle Meldungen entfernen</strong> entfernt alle.</p>",
                        "<p>Pupils raise one of seven signs: Question (Frage), Thumbs up (Daumen hoch), Thumbs down (Daumen runter), Done (Fertig), Break (Pause), Slower, please (Bitte langsamer), Faster, please (Bitte schneller).</p>\n<p>The tile shows the sign and the order of the signs: <em>1.</em>, <em>2.</em> … A click on the sign removes it. <strong>Remove all signs</strong> (Alle Meldungen entfernen) removes all.</p>"),
                    "shots": [{
                        "img": "signs-teacher", "src": "classroom-signs", "crop": ["window", 0, 0, 600, 290], "narrow": True,
                        "alt": ("Die App Klassenraum: Auf der Kachel 02 steht 1. mit dem Zeichen Frage, auf der Kachel 03 steht 2. mit dem Zeichen Fertig.",
                                "The app Classroom: the tile 02 shows 1. with the sign Question, the tile 03 shows 2. with the sign Done."),
                        "caption": ("Zwei Meldungen in ihrer Reihenfolge.", "Two signs in their order."),
                    }],
                },
                {
                    "id": "power", "title": ("Gerätesteuerung", "Device control"),
                    "text": (
                        "<p><strong>Alle Geräte einschalten</strong>, <strong>Alle Geräte neu starten</strong> und <strong>Alle Geräte ausschalten</strong> gelten für den ganzen Raum. Vor dem Neustart und dem Ausschalten fragt die App nach. Danach geschieht es sofort. Nicht Gespeichertes geht verloren.</p>\n<p>Ein ausgeschaltetes Gerät behält seine Kachel mit dem Knopf <em>Einschalten</em>. Einschalten geht nur mit Netzwerkkabel und mit Wake-on-LAN in der Firmware des Geräts.</p>",
                        "<p><strong>Switch on all devices</strong> (Alle Geräte einschalten), <strong>Restart all devices</strong> (Alle Geräte neu starten) and <strong>Switch off all devices</strong> (Alle Geräte ausschalten) apply to the whole room. Before a restart and before switching off the app asks. Then it happens at once. Unsaved work is lost.</p>\n<p>A device that is off keeps its tile with the button <em>Switch on</em> (Einschalten). Switching on works only with a network cable and with Wake-on-LAN in the device's firmware.</p>"),
                },
            ],
        },
        {
            "id": "pupils", "eyebrow": ("Auf den Geräten der Klasse", "On the devices of the class"),
            "heading": ("Was Schüler:innen sehen", "What pupils see"),
            "fork": True,
            "cards": [
                {
                    "title": ("Bildschirm ist gesperrt", "Screen is locked (Bildschirm ist gesperrt)"),
                    "shots": [{
                        "img": "locked", "src": "pupil-gesperrt", "crop": [460, 300, 1000, 480], "narrow": True,
                        "alt": ("Der Bildschirm eines Geräts der Klasse: ein Schloss und der Text Bildschirm ist gesperrt.",
                                "The screen of a device of the class: a lock and the text Bildschirm ist gesperrt (screen is locked)."),
                        "caption": ("Ein gesperrter Bildschirm.", "A locked screen."),
                    }],
                    "text": (
                        "<p>Tastatur und Maus reagieren nicht. Die Programme laufen weiter, nichts geht verloren.</p>",
                        "<p>Keyboard and mouse do not respond. The programs keep running, nothing is lost.</p>"),
                },
                {
                    "title": ("Internet, Webfilter, Laufwerke, LocalSend, Sticks und Geräte", "Internet, web filter, drives, LocalSend, sticks and devices"),
                    "shots": [{
                        "img": "blocks-quick-settings", "src": "classroom-blocks-quick-settings", "crop": [1490, 530, 430, 550],
                        "alt": ("Gerät der Klasse: rechts in der Taskleiste je ein weißes Symbol für Internet, Webfilter, Netzlaufwerke, LocalSend, USB-Sticks und Mediengeräte. Das offene Schnelleinstellungsmenü nennt oben Internet gesperrt, Webfilter an, Netzlaufwerke gesperrt, LocalSend gesperrt, USB-Sticks gesperrt und Mediengeräte gesperrt.",
                                "Pupil device: at the right of the taskbar a white icon each for internet, web filter, network drives, LocalSend, USB sticks and media devices. The open quick settings menu names at the top Internet gesperrt, Webfilter an, Netzlaufwerke gesperrt, LocalSend gesperrt, USB-Sticks gesperrt and Mediengeräte gesperrt."),
                        "caption": (
                            "Symbole in der Taskleiste, Zeilen in den Schnelleinstellungen.",
                            "Icons in the taskbar, rows in the quick settings."),
                    }],
                    "text": (
                        "<p>Für jede Sperre steht ein weißes Symbol rechts in der Taskleiste, neben Netzwerk und Lautstärke. Die Schnelleinstellungen nennen oben jede Sperre in einer Zeile. Ein Klick auf eine Zeile hebt die Sperre nicht auf. Eine Sperre gilt bis zum Neustart des Geräts.</p>",
                        "<p>For every block there is a white icon at the right of the taskbar, beside network and volume. The quick settings name every block in a row at the top. A click on a row does not lift the block. A block lasts until the device restarts.</p>"),
                },
                {
                    "title": ("Vom Webfilter gesperrt", "Blocked by the web filter"),
                    "shots": [{
                        "img": "blocked-page", "src": "classroom-blocked-page", "crop": [590, 240, 710, 230], "narrow": True,
                        "alt": ("Die Seite Blockierte Seite in Firefox. Darunter steht: chatgpt.com gehört zur Kategorie KI.",
                                "The page Blockierte Seite (blocked page) in Firefox. Below it says that chatgpt.com is in the category KI (AI)."),
                        "caption": ("ChatGPT bei eingeschaltetem Webfilter.", "ChatGPT with the web filter on."),
                    }],
                    "text": (
                        "<p>Statt der gesperrten Seite erscheint dieser Hinweis, auch wenn sie schon offen war.</p>",
                        "<p>This notice appears instead of the blocked website, even if it was already open.</p>"),
                },
                {
                    "title": ("Gesperrter Stick", "A blocked stick"),
                    "shots": [{
                        "img": "storage-refused",
                        "alt": ("Dateien auf einem Gerät der Klasse: Ein Dialog meldet, dass der Zugriff auf STICK nicht möglich ist.",
                                "Dateien on a pupil device: a dialog says that access to STICK is not possible."),
                        "caption": ("Ein gesperrter Stick in <em>Dateien</em>.", "A blocked stick in <em>Files</em> (Dateien)."),
                    }],
                    "text": (
                        "<p><em>Dateien</em> öffnet einen gesperrten USB-Stick nicht und fragt nicht nach einem Passwort. Für das Konto <code>admin</code> gilt die Sperre nicht.</p>",
                        "<p><em>Files</em> does not open a blocked USB stick and does not ask for a password. The block does not apply to the account <code>admin</code>.</p>"),
                },
                {
                    "title": ("Fernansicht und Fernsteuerung", "Remote view and remote control"),
                    "text": (
                        "<p>Ist eine App Klassenraum mit dem Gerät verbunden, steht in der Taskleiste <em>Fernansicht aktiv</em>. Nur dann nimmt das Gerät Bilder des Bildschirms auf.</p>\n<p>Wird das Gerät gesteuert, wird die Anzeige orange und zeigt <em>Fernsteuerung aktiv</em>. Maus und Tastatur am Gerät funktionieren weiter.</p>",
                        "<p>While an app Classroom is connected with the device, the taskbar says <em>Remote view active</em> (Fernansicht aktiv). Only then does the device take pictures of the screen.</p>\n<p>While the device is controlled, the display turns orange and says <em>Remote control active</em> (Fernsteuerung aktiv). Mouse and keyboard at the device keep working.</p>"),
                },
                {
                    "title": ("Melden", "Signs"),
                    "shots": [{
                        "img": "signs-pupil", "src": "classroom-signs-pupil", "crop": [1380, 680, 540, 400], "narrow": True,
                        "alt": ("Gerät der Klasse: Das Menü der Anzeige Fernansicht aktiv ist offen. Unter Melden stehen Frage mit Haken, Daumen hoch, Daumen runter, Fertig, Pause, Bitte langsamer und Bitte schneller.",
                                "Pupil device: the menu of the display Fernansicht aktiv is open. Under Melden are Frage with a check mark, Daumen hoch, Daumen runter, Fertig, Pause, Bitte langsamer and Bitte schneller."),
                        "caption": ("<em>Melden</em> in der Taskleiste.", "<em>Raise a sign</em> in the taskbar."),
                    }],
                    "text": (
                        "<p>Auf die Anzeige klicken. Unter <em>Melden</em> stehen die sieben Zeichen. Das gewählte Zeichen hat einen Haken. Ein zweiter Klick nimmt die Meldung zurück. Melden geht nur, solange eine App Klassenraum verbunden ist.</p>",
                        "<p>Click the display. The seven signs are under <em>Raise a sign</em> (Melden). The chosen sign has a check mark. A second click takes it back. Raising a sign works only while an app Classroom is connected.</p>"),
                },
            ],
            "note": (
                "Ein Gerät ohne Schulschlüssel hat keine App Klassenraum, meldet sich nicht im Netzwerk und zeigt keine Anzeige. Die Bildschirmfotos stammen aus dem automatischen Test in virtuellen Maschinen.",
                "A device without the school key has no app Classroom, does not announce itself in the network and shows no display. The screenshots come from the automatic test in virtual machines."),
        },
        {
            "id": "setup", "eyebrow": ("Für Admins", "For admins"),
            "heading": ("In drei Schritten einrichten", "Set up in three steps"),
            "steps": [
                {
                    "id": "key", "title": (
                                     "Den Schulschlüssel einmal erzeugen",
                                     "Generate the school key once"),
                    "text": (
                        "<p>Die Seite von <a href=\"{home}config/classroom/\"><code>classroom.json</code></a> öffnen. Auf <strong>Schlüssel erzeugen</strong> klicken und <code>classroom.json</code> herunterladen. Dieselbe Datei auf jeden Installations-Stick der Schule legen. <strong>Die ganze Schule hat einen Schlüssel.</strong></p>\n<p><strong>Die Datei ist geheim.</strong> Wer sie hat, kann jedes Gerät der Schule ansehen, steuern, sperren und ausschalten. Den Stick sicher aufbewahren und die Datei nirgends sonst ablegen.</p>",
                        "<p>Open the page of <a href=\"{home}config/classroom/\"><code>classroom.json</code></a>. Click <strong>Generate key</strong> and download <code>classroom.json</code>. Put the same file on every installer stick of the school. <strong>The whole school has one key.</strong></p>\n<p><strong>The file is secret.</strong> Whoever has it can view, control, lock and switch off every device of the school. Keep the stick in a safe place and store the file nowhere else.</p>"),
                },
                {
                    "id": "devices", "title": (
                                         "Den Schlüssel auf jedes Gerät bringen",
                                         "Bring the key onto every device"),
                    "text": (
                        "<p>Ein Gerät, das von diesem Stick installiert wird, hat den Schlüssel.</p>\n<p>Bei einem schon installierten Gerät als <code>admin</code> anmelden und die <strong>Geräte-Einrichtung</strong> öffnen. Den Stick einstecken und auf der Seite <strong>USB-Stick</strong> auf <strong>Übernehmen</strong> klicken.</p>\n<p>Zur Kontrolle zeigt die Seite <em>Gerät</em> unter <em>Schulschlüssel</em> den Fingerabdruck. Er muss derselbe sein wie im Editor.</p>",
                        "<p>A device installed from this stick has the key.</p>\n<p>On a device that is already installed sign in as <code>admin</code> and open <strong>Device setup</strong>. Plug in the stick and click <strong>Apply</strong> (Übernehmen) on the page <strong>USB stick</strong> (USB-Stick).</p>\n<p>To check, the page <em>Device</em> (Gerät) shows the fingerprint under <em>School key</em> (Schulschlüssel). It must be the same as in the editor.</p>"),
                },
                {
                    "id": "teacher", "title": ("Den Lehrerrechner festlegen", "Set the teacher PC"),
                    "text": (
                        "<p>In jedem Raum auf dem Gerät für Lehrer:innen die <strong>Geräte-Einrichtung</strong> öffnen. Auf der Seite <em>Gerät</em> den Schalter <strong>Lehrerrechner</strong> einschalten und auf <em>Übernehmen</em> klicken.</p>\n<p>Auf einem Stick für genau dieses eine Gerät bewirkt <code>\"role\": \"teacher\"</code> in <a href=\"{home}config/device/\"><code>device.json</code></a> dasselbe.</p>",
                        "<p>In every room open <strong>Device setup</strong> on the teachers' device. On the page <em>Device</em> turn on the switch <strong>Teacher PC</strong> and click <em>Apply</em>.</p>\n<p>On a stick for exactly this one device, <code>\"role\": \"teacher\"</code> in <a href=\"{home}config/device/\"><code>device.json</code></a> does the same.</p>"),
                },
            ],
            "callout": (
                "<p>Die Geräte eines Raums finden einander über mDNS. Lehrerrechner und Geräte der Schüler:innen müssen im selben Netzwerksegment sein, zum Beispiel im selben WLAN oder im selben Kabelnetz des Raums. Die Geräte nehmen Verbindungen auf Port 47100 an, aber nur aus privaten Netzwerken und nur mit dem Schulschlüssel.</p>",
                "<p>The devices of a room find each other by mDNS. The teacher PC and the pupils' devices must be in the same network segment, for example the same Wi-Fi or the same wired network of the room. The devices accept connections on port 47100, but only from private networks and only with the school key.</p>"),
        },
    ],
}
