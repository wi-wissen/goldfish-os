PAGE = {
    "path": "classroom/", "order": 5, "group": "classroom", "images": "img/classroom/",
    "nav": ("Klassenraum", "Classroom management"),
    "summary": (
        "Die App Klassenraum: Kacheln, Ansehen, Sperren, Zeigen, Meldungen und Gerätesteuerung.",
        "The app Klassenraum: tiles, viewing, locking, showing, signs and device control."),
    "title": ("Klassenraum – Goldfish OS", "Classroom management – Goldfish OS"),
    "description": (
        "Die App Klassenraum von Goldfish OS: Lehrer:innen sehen die Bildschirme eines Raums, sperren Bildschirme, Internet, Netzlaufwerke, USB-Sticks und Mediengeräte, zeigen den eigenen Bildschirm, sehen Meldungen und schalten Geräte ein und aus.",
        "The app Klassenraum of Goldfish OS: teachers see the screens of a room, lock screens, internet, network drives, USB sticks and media devices, show their own screen, see signs and switch devices on and off."),
    "h1": ("Der <em>Klassenraum</em>.", "The <em>classroom</em> app."),
    "lead": (
        "Eine Kachel pro Gerät des Raums, eine Leiste für alles, was für alle gilt. Auf den Geräten der Schüler:innen bleibt sichtbar, was gerade gilt.",
        "One tile per device of the room, one pane for everything that applies to all. The pupils' devices show what is in force."),
    "sections": [
        {
            "id": "open", "eyebrow": ("Öffnen", "Opening"),
            "heading": ("Klassenraum öffnen", "Open Klassenraum"),
            "intro": (
                "Die App <strong>Klassenraum</strong> steht im Startmenü jedes Geräts mit dem <a href=\"{home}config/classroom/\">Schulschlüssel</a> (<em>Alle Apps</em>). Wie sie sich öffnet, hängt vom Gerät ab.",
                "The app <strong>Klassenraum</strong> is in the start menu of every device with the <a href=\"{home}config/classroom/\">school key</a> (<em>Alle Apps</em>). How it opens depends on the device."),
            "steps": [
                {
                    "id": "teacher-pc", "title": ("Am Lehrerrechner", "At the teacher PC"),
                    "text": (
                        "<p>Ohne Passwort. Der Lehrerrechner selbst erscheint nicht unter den Kacheln. Wie ein Gerät zum <a href=\"#teacher\">Lehrerrechner</a> wird, steht unten.</p>",
                        "<p>Without a password. The teacher PC itself is not among the tiles. How a device becomes the <a href=\"#teacher\">teacher PC</a> is described below.</p>"),
                    "shots": [{
                        "img": "app-overview", "src": "classroom-sidebar", "crop": "window",
                        "alt": ("Die App Klassenraum: links die Kacheln der Geräte r12-02 und r12-03, rechts die Leiste Alle Geräte.",
                                "The app Klassenraum: at the left the tiles of the devices r12-02 and r12-03, at the right the pane Alle Geräte."),
                        "caption": ("<em>Klassenraum</em> mit zwei Geräten im Raum r12.", "<em>Klassenraum</em> with two devices in room r12."),
                    }],
                },
                {
                    "id": "admin", "title": ("An jedem anderen Gerät", "At any other device"),
                    "tag": ("Admin-Passwort", "Admin password"),
                    "text": (
                        "<p>GNOME fragt in einem Dialog nach dem Passwort des Admins. Mit dem richtigen öffnet sich die App, ein falsches öffnet nichts. Gemerkt wird es nicht: Beim nächsten Start fragt GNOME wieder.</p>",
                        "<p>GNOME asks for the admin's password in a dialog. The right one opens the app, a wrong one opens nothing. It is not remembered: the next start asks again.</p>"),
                    "shots": [{
                        "img": "open-admin", "src": "classroom-polkit-dialog", "crop": [650, 300, 620, 480], "narrow": True,
                        "alt": ("Der GNOME-Dialog Anmeldung erforderlich: Zum Öffnen der Raumübersicht ist eine Anmeldung nötig, mit dem Konto Admin und einem Feld für das Passwort.",
                                "GNOME's dialog Anmeldung erforderlich (authentication required): to open the room overview a sign-in is needed, with the account Admin and a field for the password."),
                        "caption": ("Der Dialog von GNOME.", "GNOME's dialog."),
                    }],
                },
                {
                    "id": "signed-in", "title": ("Angemeldet als Lehrer:in", "Signed in as a teacher"),
                    "tag": ("Mit Schulserver", "With a school server"),
                    "text": (
                        "<p>Wer als Lehrer:in in <strong>Meine Dateien</strong> angemeldet ist, öffnet die App ohne Admin-Passwort, bis zur Abmeldung, längstens bis Mitternacht. Schüler:innen bekommen die Berechtigung nie. Einrichtung und Bilder: <a href=\"{server}classroom/\">Klassenraum mit Anmeldung</a>.</p>",
                        "<p>Whoever is signed in to <strong>Meine Dateien</strong> as a teacher opens the app without the admin password, until sign-out, at most until midnight. Pupils never get the permission. Setup and pictures: <a href=\"{server}classroom/\">Classroom by sign-in</a>.</p>"),
                    "shots": [{
                        "img": "open-signed-in", "src": "klassenraum-lehrerin", "crop": "window",
                        "alt": ("Die App Klassenraum auf einem Gerät, an dem eine Lehrerin angemeldet ist: ihr Anmeldename steht in der Taskleiste.",
                                "The app Klassenraum on a device where a teacher is signed in: the sign-in name is in the taskbar."),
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
                        "<p>Eine Kachel zeigt ein kleines Bild des Bildschirms, den Platz (die Nummer im Gerätenamen) und, wer in <em>Meine Dateien</em> angemeldet ist. Die Kacheln sind nach Platz sortiert. Ein Schloss oder ein Symbol auf der Kachel zeigt, was gesperrt ist; eine Meldung steht mit ihrer Nummer darauf.</p>\n<p>Ohne Bild sagt die Kachel, warum: ausgeschaltet oder nicht im Netz, Bildschirm aus, keine Sitzung. Ein Gerät, das bei offener App eingeschaltet oder neu gestartet wird, trägt <em>Neu</em> oder <em>Neu gestartet</em>.</p>",
                        "<p>A tile shows a small picture of the screen, the seat (the number in the device name) and who is signed in to <em>Meine Dateien</em>. The tiles are sorted by seat. A lock or a symbol on the tile shows what is blocked; a sign stands on it with its number.</p>\n<p>Without a picture the tile says why: switched off or not in the network, screen off, no session. A device that is switched on or restarted while the app is open carries <em>Neu</em> (new) or <em>Neu gestartet</em> (restarted).</p>"),
                },
                {
                    "id": "tile-menu", "title": ("Das Menü einer Kachel", "A tile's menu"),
                    "text": (
                        "<p>Die drei Punkte öffnen das Menü, auch ein Rechtsklick auf die Kachel. Es gilt für dieses eine Gerät und hat dieselben Aktionen wie die Leiste <em>Alle Geräte</em>, dazu <em>Ansehen</em>, <em>Steuern</em> und <em>Meldung entfernen</em>.</p>",
                        "<p>The three dots open the menu, as does a right click on the tile. It is for this one device and has the same actions as the pane <em>Alle Geräte</em>, plus <em>Ansehen</em>, <em>Steuern</em> and <em>Meldung entfernen</em>.</p>"),
                    "shots": [{
                        "img": "tile-menu", "src": "classroom-tile-menu", "crop": "window",
                        "alt": ("Das Menü der Kachel r12-02: Ansehen, Steuern, Sperren, Entsperren, Internet gesperrt, Netzlaufwerke gesperrt, USB-Sticks gesperrt, Mediengeräte gesperrt, Bildschirm zeigen, Im Fenster zeigen, Meldung entfernen, Einschalten, Neu starten, Ausschalten.",
                                "The menu of the tile r12-02: Ansehen, Steuern, Sperren, Entsperren, Internet gesperrt, Netzlaufwerke gesperrt, USB-Sticks gesperrt, Mediengeräte gesperrt, Bildschirm zeigen, Im Fenster zeigen, Meldung entfernen, Einschalten, Neu starten, Ausschalten."),
                        "caption": ("Das Menü einer Kachel.", "A tile's menu."),
                    }],
                },
                {
                    "id": "room", "title": ("Raum und Anordnung", "Room and arrangement"),
                    "text": (
                        "<p>Oben steht der Raum (<em>Raum r12</em>). Die App beginnt mit ihrem eigenen Raum und bietet die Räume aus <a href=\"{home}config/rooms/\"><code>rooms.json</code></a> und jeden Raum an, den sie im Netz findet.</p>\n<p><em>Anordnen</em> stellt die Kacheln wie die Plätze im Raum: ziehen, leere Felder sind Gänge. <em>Nach Platznummer</em> verwirft die Anordnung.</p>",
                        "<p>The room is at the top (<em>Raum r12</em>). The app starts with its own room and offers the rooms of <a href=\"{home}config/rooms/\"><code>rooms.json</code></a> and every room it finds in the network.</p>\n<p><em>Anordnen</em> (arrange) places the tiles like the seats in the room: drag them, empty cells are aisles. <em>Nach Platznummer</em> (by seat number) forgets the arrangement.</p>"),
                },
                {
                    "id": "view", "title": ("Ansehen", "View"),
                    "text": (
                        "<p>Ein Klick auf eine Kachel öffnet die große Ansicht: der ganze Bildschirm des Geräts, scharf genug zum Lesen. Oben stehen <em>Ansehen</em> und <em>Steuern</em>, Pfeile zum vorigen und nächsten Platz, ein Knopf, der nur dieses Gerät sperrt, und das Menü mit den übrigen Aktionen. Der Pfeil zurück führt zur Übersicht.</p>\n<p><em>Steuern</em> gibt Maus und Tastatur des Geräts an den Lehrerrechner, etwa um bei einer Einstellung zu helfen. Das geht nur, solange das Gerät nicht gesperrt ist.</p>",
                        "<p>A click on a tile opens the large view: the whole screen of the device, sharp enough to read. At the top are <em>Ansehen</em> (view) and <em>Steuern</em> (control), arrows to the previous and next seat, a button that locks only this device, and the menu with the other actions. The arrow back returns to the overview.</p>\n<p><em>Steuern</em> hands the device's mouse and keyboard to the teacher PC, for example to help with a setting. This works only while the device is not locked.</p>"),
                    "shots": [{
                        "img": "view", "src": "classroom-view", "crop": [322, 88, 1276, 856],
                        "alt": ("Die große Ansicht des Geräts r12-02: oben Ansehen und Steuern, Pfeile und der Knopf Sperren, darunter der Bildschirm des Geräts.",
                                "The large view of the device r12-02: at the top Ansehen and Steuern, arrows and the button Sperren, below it the device's screen."),
                        "caption": ("Die große Ansicht.", "The large view."),
                    }],
                },
            ],
        },
        {
            "id": "all", "eyebrow": ("Alle Geräte", "All devices"),
            "heading": ("Die Leiste <em>Alle Geräte</em>", "The pane <em>Alle Geräte</em>"),
            "intro": (
                "Rechts neben den Kacheln. Sie gilt für alle Geräte des Raums.",
                "At the right of the tiles. It applies to all devices of the room."),
            "steps": [
                {
                    "id": "lock", "title": ("Sperren", "Lock"),
                    "text": (
                        "<p>Fünf Schalter, die für alle Geräte gelten:</p>\n<ul>\n<li><strong>Bildschirme</strong>: Eine dunkle Fläche, Tastatur und Maus ruhen. Die Programme laufen dahinter weiter.</li>\n<li><strong>Internet</strong>: Die Geräte erreichen nur noch das lokale Schulnetz. Drucken, Netzlaufwerke und Klassenraum gehen weiter.</li>\n<li><strong>Netzlaufwerke</strong>: Die Laufwerke von <em>Meine Dateien</em> werden getrennt, die Anmeldung wird abgelehnt.</li>\n<li><strong>USB-Sticks</strong>: Sticks, externe Festplatten und SD-Karten werden geschlossen und lassen sich nicht öffnen.</li>\n<li><strong>Mediengeräte</strong>: Handys, Kameras und Player werden getrennt. Webcam, Mikrofon, Headset, Tastatur und Maus gehen weiter.</li>\n</ul>\n<p>Ein Schalter gilt auch für Geräte, die zurückkommen, bis er ausgeschaltet wird oder das Gerät neu startet. Weichen Geräte ab, steht daneben, für wie viele die Sperre gilt, etwa <em>1 von 2</em>.</p>",
                        "<p>Five switches that apply to all devices:</p>\n<ul>\n<li><strong>Bildschirme</strong> (screens): a dark area, keyboard and mouse rest. The programs keep running behind it.</li>\n<li><strong>Internet</strong>: the devices reach only the local school network. Printing, network drives and the classroom keep working.</li>\n<li><strong>Netzlaufwerke</strong> (network drives): the drives of <em>Meine Dateien</em> are disconnected, the sign-in is refused.</li>\n<li><strong>USB-Sticks</strong> (USB sticks): sticks, external disks and SD cards are closed and cannot be opened.</li>\n<li><strong>Mediengeräte</strong> (media devices): phones, cameras and players are disconnected. Webcam, microphone, headset, keyboard and mouse keep working.</li>\n</ul>\n<p>A switch also applies to devices that come back, until it is switched off or the device restarts. If devices differ, the number beside it says for how many the block holds, for example <em>1 von 2</em> (1 of 2).</p>"),
                    "shots": [{
                        "img": "pane-lock", "src": "classroom-mixed", "crop": "window",
                        "alt": ("Die Leiste Alle Geräte: Der Schalter USB-Sticks ist an, daneben 1 von 2. Eine der beiden Kacheln trägt das Symbol für gesperrte USB-Sticks.",
                                "The pane Alle Geräte: the switch USB-Sticks is on, beside it 1 von 2. One of the two tiles carries the symbol for blocked USB sticks."),
                        "caption": ("<em>USB-Sticks</em> gesperrt, für ein Gerät von zwei.", "<em>USB-Sticks</em> blocked, for one device of two."),
                    }],
                },
                {
                    "id": "show", "title": ("Zeigen", "Show"),
                    "text": (
                        "<p>Unter <strong>Zeigen als</strong> <em>Vollbild</em> oder <em>Fenster</em> wählen, dann <strong>Bildschirm zeigen</strong>: Die Geräte zeigen den Bildschirm des Lehrerrechners. Die App wird dabei minimiert.</p>\n<p>Beenden: In der Taskleiste steht orange <strong>Bildschirm wird gezeigt</strong>; ein Klick darauf und <strong>Zeigen beenden</strong> hört auf. Gesetzte Sperren gelten weiter. Mehr: <a href=\"{classroom}show/\">Bildschirm zeigen</a>.</p>",
                        "<p>Choose <em>Vollbild</em> (full screen) or <em>Fenster</em> (window) in <strong>Zeigen als</strong>, then <strong>Bildschirm zeigen</strong>: the devices show the screen of the teacher PC. The app is minimised meanwhile.</p>\n<p>To end it, the taskbar says <strong>Bildschirm wird gezeigt</strong> in orange; a click on it and <strong>Zeigen beenden</strong> stops. Blocks that are set stay in force. More: <a href=\"{classroom}show/\">Showing the screen</a>.</p>"),
                    "shots": [{
                        "img": "show-indicator-menu", "src": "show-indicator-menu", "crop": [1180, 900, 740, 180],
                        "alt": ("Die Taskleiste des Lehrerrechners: orange Bildschirm wird gezeigt, darüber das Menü mit Zeigen beenden.",
                                "The teacher PC's taskbar: the orange Bildschirm wird gezeigt with its menu Zeigen beenden."),
                        "caption": ("<em>Bildschirm wird gezeigt</em> in der Taskleiste.", "<em>Bildschirm wird gezeigt</em> in the taskbar."),
                    }],
                },
                {
                    "id": "signs", "title": ("Meldungen", "Signs"),
                    "text": (
                        "<p>Die Klasse zeigt eines von sieben Zeichen: Frage, Daumen hoch, Daumen runter, Fertig, Pause, Bitte langsamer, Bitte schneller. Die Kachel zeigt es mit seinem Platz in der Reihenfolge, <em>1.</em>, <em>2.</em> … Ein Klick darauf entfernt es. <strong>Alle Meldungen entfernen</strong> entfernt alle.</p>",
                        "<p>The class raises one of seven signs: Frage (question), Daumen hoch (thumbs up), Daumen runter (thumbs down), Fertig (done), Pause (break), Bitte langsamer (slower, please), Bitte schneller (faster, please). The tile shows it with its place in the order, <em>1.</em>, <em>2.</em> … A click on it removes it. <strong>Alle Meldungen entfernen</strong> removes all.</p>"),
                },
                {
                    "id": "power", "title": ("Gerätesteuerung", "Device control"),
                    "text": (
                        "<p><strong>Alle Geräte einschalten</strong>, <strong>neu starten</strong> und <strong>ausschalten</strong>. Neustart und Ausschalten fragen vorher nach und geschehen dann sofort; nicht Gespeichertes geht verloren. Ausgeschaltete Geräte behalten ihre Kachel mit dem Knopf <em>Einschalten</em>.</p>\n<p>Einschalten braucht Wake-on-LAN in der Firmware des Geräts und ein Netzwerkkabel.</p>",
                        "<p><strong>Alle Geräte einschalten</strong> (switch on), <strong>neu starten</strong> (restart) and <strong>ausschalten</strong> (switch off) for all devices. Restart and switching off ask first and then happen at once; unsaved work is lost. Devices that are off keep their tile with the button <em>Einschalten</em>.</p>\n<p>Switching on needs Wake-on-LAN in the device's firmware and a network cable.</p>"),
                },
                {
                    "id": "narrow", "title": ("Schmales Fenster", "Narrow window"),
                    "text": (
                        "<p>In einem schmalen Fenster oder bei ausgeblendeter Leiste steht alles aus <em>Alle Geräte</em> oben im Menü <strong>Geräte</strong>: dieselben Schalter und Aktionen.</p>",
                        "<p>In a narrow window, or with the pane hidden, everything from <em>Alle Geräte</em> is in the menu <strong>Geräte</strong> at the top: the same switches and actions.</p>"),
                    "shots": [{
                        "img": "menu-narrow", "src": "classroom-menu-narrow", "crop": "window",
                        "alt": ("Die App Klassenraum in einem schmalen Fenster: Das Menü Geräte ist offen mit den Schaltern Bildschirme gesperrt, Internet gesperrt, Netzlaufwerke gesperrt, USB-Sticks gesperrt und Mediengeräte gesperrt, darunter Bildschirm zeigen, Meldungen und Gerätesteuerung.",
                                "The app Klassenraum in a narrow window: the menu Geräte is open with the switches Bildschirme gesperrt, Internet gesperrt, Netzlaufwerke gesperrt, USB-Sticks gesperrt and Mediengeräte gesperrt, below them showing, signs and device control."),
                        "caption": ("Das Menü <em>Geräte</em>.", "The menu <em>Geräte</em>."),
                    }],
                },
            ],
        },
        {
            "id": "pupils", "eyebrow": ("Auf den Geräten der Klasse", "On the devices of the class"),
            "heading": ("Was Schüler:innen sehen", "What pupils see"),
            "fork": True,
            "cards": [
                {
                    "title": ("Bildschirm ist gesperrt", "Bildschirm ist gesperrt"),
                    "shots": [{
                        "img": "locked", "src": "pupil-gesperrt", "crop": [460, 300, 1000, 480], "narrow": True,
                        "alt": ("Der Bildschirm eines Geräts der Klasse: ein Schloss und der Text Bildschirm ist gesperrt.",
                                "The screen of a device of the class: a lock and the text Bildschirm ist gesperrt (screen is locked)."),
                        "caption": ("Ein gesperrter Bildschirm.", "A locked screen."),
                    }],
                    "text": (
                        "<p>Alle Eingaben ruhen. Nichts geht verloren: Die Programme laufen dahinter weiter.</p>",
                        "<p>All input rests. Nothing is lost: the programs keep running behind it.</p>"),
                },
                {
                    "title": ("Internet, Laufwerke, Sticks und Geräte", "Internet, drives, sticks and devices"),
                    "shots": [{
                        "img": "blocks-quick-settings",
                        "alt": ("Schülergerät: rechts in der Taskleiste je ein weißes Symbol für Internet, Netzlaufwerke, USB-Sticks und Mediengeräte; das offene Schnelleinstellungsmenü nennt oben Internet gesperrt, Netzlaufwerke gesperrt, USB-Sticks gesperrt und Mediengeräte gesperrt.",
                                "Pupil device: at the right of the taskbar a white icon each for internet, network drives, USB sticks and media devices; the open quick settings menu names at the top Internet gesperrt, Netzlaufwerke gesperrt, USB-Sticks gesperrt and Mediengeräte gesperrt."),
                        "caption": ("Symbole in der Systemgruppe, Zeilen in den Schnelleinstellungen.", "Icons in the system group, rows in the quick settings."),
                    }],
                    "text": (
                        "<p>Jede Sperre ist ein weißes Symbol in der Systemgruppe rechts in der Taskleiste, neben Netzwerk und Lautstärke. Das Menü der Schnelleinstellungen nennt sie oben, je eine Zeile pro Sperre. Die Zeilen heben nichts auf; eine Sperre gilt bis zum Neustart des Geräts.</p>",
                        "<p>Every block is a white icon in the system group at the right of the taskbar, beside network and volume. The quick settings menu names them at the top, one row per block. The rows lift nothing; a block lasts until the device restarts.</p>"),
                },
                {
                    "title": ("Gesperrter Stick", "A blocked stick"),
                    "shots": [{
                        "img": "storage-refused",
                        "alt": ("Dateien auf einem Schülergerät: Ein Dialog meldet, dass der Zugriff auf STICK nicht möglich ist.",
                                "Dateien on a pupil device: a dialog says that access to STICK is not possible."),
                        "caption": ("Ein gesperrter Stick in <em>Dateien</em>.", "A blocked stick in <em>Dateien</em>."),
                    }],
                    "text": (
                        "<p>Ein gesperrter Stick öffnet sich in <em>Dateien</em> nicht, ohne nach einem Passwort zu fragen. Das Admin-Konto ist nicht betroffen.</p>",
                        "<p>A blocked stick does not open in <em>Dateien</em>, and no password is asked. The admin account is not affected.</p>"),
                },
                {
                    "title": ("Zeigen", "Showing"),
                    "text": (
                        "<p>Das Gerät zeigt den Bildschirm des Lehrerrechners im Vollbild, dann ruhen Maus und Tastatur, oder in einem Fenster <em>Lehrerrechner</em> neben der eigenen Arbeit. Nur Bild, kein Ton. Bilder: <a href=\"{classroom}show/\">Bildschirm zeigen</a>.</p>",
                        "<p>The device shows the teacher PC's screen full screen, then mouse and keyboard rest, or in a window <em>Lehrerrechner</em> next to the pupil's own work. Picture only, no sound. Pictures: <a href=\"{classroom}show/\">Showing the screen</a>.</p>"),
                },
                {
                    "title": ("Fernansicht und Fernsteuerung", "Remote view and remote control"),
                    "text": (
                        "<p>Solange die App irgendeines Geräts verbunden ist, steht in der Taskleiste <em>Fernansicht aktiv</em>; nur dann werden Bilder des Bildschirms aufgenommen. Wird das Gerät gesteuert, wird die Anzeige orange und sagt <em>Fernsteuerung aktiv</em>; Maus und Tastatur am Gerät gehen weiter.</p>",
                        "<p>While the app of any device is connected, the taskbar says <em>Fernansicht aktiv</em> (remote view active); only then are pictures of the screen taken. While the device is controlled, the display turns orange and says <em>Fernsteuerung aktiv</em> (remote control active); mouse and keyboard at the device keep working.</p>"),
                },
                {
                    "title": ("Melden", "Signs"),
                    "text": (
                        "<p>Ein Klick auf die Anzeige öffnet unter <em>Melden</em> die sieben Zeichen. Das gewählte hat einen Haken; ein zweiter Klick nimmt es zurück. Melden geht nur, solange die App verbunden ist.</p>",
                        "<p>A click on the display opens the seven signs under <em>Melden</em>. The chosen one has a check mark; a second click takes it back. Raising a sign works only while the app is connected.</p>"),
                },
            ],
            "note": (
                "Ohne den Schulschlüssel hat ein Gerät nichts davon: keine App, keine Anmeldung im Netz, keine Anzeige. Die Bildschirmfotos stammen aus dem automatischen Test in virtuellen Maschinen.",
                "Without the school key a device has none of this: no app, no announcement in the network, no display. The screenshots come from the automatic test in virtual machines."),
        },
        {
            "id": "setup", "eyebrow": ("Für Admins", "For admins"),
            "heading": ("In drei Schritten einrichten", "Set up in three steps"),
            "steps": [
                {
                    "id": "key", "title": ("Den Schulschlüssel erzeugen, einmal", "Make the school key, once"),
                    "text": (
                        "<p>Die Seite von <a href=\"{home}config/classroom/\"><code>classroom.json</code></a> öffnen, <strong>Schlüssel erzeugen</strong> drücken und <code>classroom.json</code> herunterladen. Es ist <strong>ein Schlüssel für die ganze Schule</strong>: nur einmal erzeugen und dieselbe Datei auf jeden Installations-Stick legen.</p>\n<p>Die Datei ist geheim: Wer sie hat, kann jedes Gerät der Schule ansehen, steuern, sperren und ausschalten. Den Stick sicher aufbewahren, die Datei sonst nirgends ablegen.</p>",
                        "<p>Open the page of <a href=\"{home}config/classroom/\"><code>classroom.json</code></a>, press <strong>Generate key</strong> and download <code>classroom.json</code>. It is <strong>one key for the whole school</strong>: make it once and put the same file on every installer stick.</p>\n<p>The file is secret: whoever has it can view, control, lock and switch off every device of the school. Keep the stick safe and the file nowhere else.</p>"),
                },
                {
                    "id": "devices", "title": ("Auf jedes Gerät bringen", "Bring it onto every device"),
                    "text": (
                        "<p>Ein vom Stick installiertes Gerät hat den Schlüssel. Ein schon installiertes Gerät bekommt ihn vom Stick: als <code>admin</code> anmelden, <strong>Geräte-Einrichtung</strong> öffnen, den Stick einstecken und auf der Seite <strong>USB-Stick</strong> <strong>Übernehmen</strong> drücken. Die Seite <em>Gerät</em> zeigt unter <em>Schulschlüssel</em> den Fingerabdruck; es muss der sein, den der Editor beim Erzeugen angezeigt hat.</p>",
                        "<p>A device installed from the stick has the key. A device that is already installed gets it from the stick: sign in as <code>admin</code>, open <strong>Device setup</strong>, plug in the stick and press <strong>Apply</strong> on the page <strong>USB-Stick</strong>. The page <em>Gerät</em> shows the fingerprint under <em>Schulschlüssel</em>; it must be the one the editor showed when making the key.</p>"),
                },
                {
                    "id": "teacher", "title": ("Den Lehrerrechner festlegen", "Set the teacher PC"),
                    "text": (
                        "<p>Auf dem Gerät für Lehrer:innen in jedem Raum: in der <strong>Geräte-Einrichtung</strong>, Seite <em>Gerät</em>, <strong>Lehrerrechner</strong> einschalten und <em>Übernehmen</em> drücken. Für einen Stick, der nur dieses Gerät installiert, tut <code>\"role\": \"teacher\"</code> in <a href=\"{home}config/device/\"><code>device.json</code></a> dasselbe.</p>",
                        "<p>On the teachers' device in every room: in <strong>Device setup</strong>, page <em>Gerät</em>, switch on <strong>Lehrerrechner</strong> and press <em>Übernehmen</em>. For a stick that installs only this device, <code>\"role\": \"teacher\"</code> in <a href=\"{home}config/device/\"><code>device.json</code></a> does the same.</p>"),
                },
            ],
            "callout": (
                "<p>Die Geräte eines Raums finden einander im lokalen Netz (mDNS). Lehrerrechner und Geräte der Schüler:innen müssen deshalb im selben Netzsegment sein, zum Beispiel im selben WLAN oder im selben Kabelnetz des Raums. Die Geräte nehmen Verbindungen auf Port 47100 nur aus privaten Netzen an, und nur mit dem Schulschlüssel.</p>",
                "<p>The devices of a room find each other in the local network (mDNS). The teacher PC and the pupils' devices must therefore be in the same network segment, for example the same Wi-Fi or the same wired network of the room. The devices accept connections on port 47100 only from private networks, and only with the school key.</p>"),
        },
    ],
}
