PAGE = {
    "path": "server/classroom/", "order": 70,
    "nav": ("Klassenraum mit Anmeldung, Geräte schalten", "Classroom by sign-in, switching devices"),
    "summary": (
        "Lehrer:innen öffnen Klassenraum mit ihrer Anmeldung, ohne Admin-Passwort. Der Admin schaltet Geräte in der Geräteliste ein und aus.",
        "Teachers open the app Classroom with their sign-in, without the admin password. The admin switches devices on and off in the device list."),
    "title": ("Klassenraum mit Anmeldung und Geräte schalten – Goldfish OS", "Classroom by sign-in and switching devices – Goldfish OS"),
    "description": (
        "Mit dem Schulserver von Goldfish OS öffnen Lehrer:innen die App Klassenraum mit ihrer Anmeldung. Der Admin schaltet Geräte in der Geräteliste ein und aus oder startet sie neu.",
        "With the school server of Goldfish OS teachers open the app Classroom with their sign-in. The admin switches devices on and off or restarts them in the device list."),
    "h1": ("Klassenraum <em>mit Anmeldung</em>.", "Classroom <em>by sign-in</em>."),
    "lead": (
        "Mit einem Schulserver öffnen Lehrer:innen die App Klassenraum mit ihrer Anmeldung, ohne Admin-Passwort. Der Admin schaltet Geräte in der Geräteliste ein und aus.",
        "With a school server teachers open the app Classroom with their sign-in, without the admin password. The admin switches devices on and off in the device list."),
    "sections": [
        {
            "id": "teachers", "eyebrow": ("Im Unterricht", "In the lesson"),
            "heading": ("Klassenraum für Lehrer:innen", "The classroom app for teachers"),
            "steps": [
                {
                    "id": "key", "title": (
                                     "Den Schulschlüssel auf den Schulserver bringen",
                                     "Bring the school key onto the school server"),
                    "tag": ("Admin, einmal", "Admin, once"),
                    "text": (
                        "<p>Den Stick mit <a href=\"{home}config/classroom/\"><code>classroom.json</code></a> am Schulserver einstecken. In der <em>Geräte-Einrichtung</em> auf der Seite <em>USB-Stick</em> auf <em>Übernehmen</em> klicken. Danach dort <em>Klassenraum</em> einmal mit dem Admin-Passwort öffnen. Dann kann der Schulserver den Schlüssel verschlüsselt verteilen.</p>\n<p>Jedes Gerät behält den Schulschlüssel. Lehrerrechner und Admin-Passwort öffnen Klassenraum deshalb auch, wenn der Schulserver ausgeschaltet ist. Der Schulserver ergänzt nur die Anmeldung für Lehrer:innen.</p>",
                        "<p>Plug the stick with <a href=\"{home}config/classroom/\"><code>classroom.json</code></a> into the school server. In <em>Device setup</em> click <em>Apply</em> (Übernehmen) on the page <em>USB stick</em> (USB-Stick). Then open <em>Classroom</em> there once with the admin password. After that the school server can hand out the key in encrypted form.</p>\n<p>Every device keeps the school key. So the teacher PC and the admin password open Classroom also while the school server is off. The school server only adds the sign-in for teachers.</p>"),
                },
                {
                    "id": "open", "title": ("Anmelden, Klassenraum öffnen", "Sign in, open Classroom"),
                    "text": (
                        "<p>Als Lehrer:in in <strong>Meine Dateien</strong> anmelden und <strong>Klassenraum</strong> öffnen. Die App zeigt die Bildschirme des Raums und fragt nicht nach dem Admin-Passwort.</p>\n<p>Das gilt bis zur Abmeldung, längstens bis Mitternacht. Schüler:innen können die App nie öffnen.</p>",
                        "<p>Sign in to <strong>My files</strong> (Meine Dateien) as a teacher and open <strong>Classroom</strong> (Klassenraum). The app shows the screens of the room and does not ask for the admin password.</p>\n<p>This lasts until sign-out, at most until midnight. Pupils can never open the app.</p>"),
                    "shots": [{
                        "img": "classroom-teacher", "src": "klassenraum-lehrerin", "crop": ["window", 0, 0, 1180, 400],
                        "alt": ("Die App Klassenraum auf dem Gerät einer angemeldeten Lehrerin: die Bildschirme zweier Geräte des Raums r12, rechts die Leiste Alle Geräte mit den Schaltern zum Sperren.",
                                "The app Classroom on the device of a signed-in teacher: the screens of two devices of room r12, at the right the pane Alle Geräte with the switches to lock."),
                        "caption": ("<em>Klassenraum</em>, geöffnet mit der Anmeldung.", "<em>Classroom</em>, opened by sign-in."),
                    }],
                },
                {
                    "id": "lock", "title": ("Sperren wie gewohnt", "Lock as usual"),
                    "text": (
                        "<p>Der Schalter <em>Bildschirme</em> in der Leiste <em>Alle Geräte</em> sperrt die Bildschirme der Klasse. Alles Weitere steht unter <a href=\"{home}classroom/\">Klassenraum</a>.</p>",
                        "<p>The switch <em>Screens</em> (Bildschirme) in the pane <em>All devices</em> (Alle Geräte) locks the screens of the class. Everything else is under <a href=\"{home}classroom/\">Classroom management</a>.</p>"),
                    "shots": [{
                        "img": "classroom-locked", "src": "pupil-gesperrt", "crop": [460, 300, 1000, 480], "narrow": True,
                        "alt": ("Der Bildschirm eines Geräts der Klasse: ein Schloss und der Text Bildschirm ist gesperrt.",
                                "The screen of a device of the class: a lock and the text Bildschirm ist gesperrt (screen is locked)."),
                        "caption": ("Auf den Geräten der Klasse.", "On the devices of the class."),
                    }],
                },
            ],
        },
        {
            "id": "power", "eyebrow": ("Für Admins", "For admins"),
            "heading": ("Geräte aus der Liste schalten", "Switch devices from the list"),
            "fork": True,
            "steps": [
                {
                    "id": "menu", "title": ("Das Menü eines Geräts", "A device's menu"),
                    "text": (
                        "<p>In der App <strong>Schulserver</strong> die Seite <em>Geräte</em> öffnen. Das Menü am Ende jeder Zeile hat <em>Einschalten</em>, <em>Neu starten</em>, <em>Ausschalten</em> und <em>Update jetzt laden</em>.</p>\n<p>Das Menü oben in der Leiste gilt für alle angezeigten Geräte, zum Beispiel für einen Raum.</p>",
                        "<p>In the app <strong>School server</strong> (Schulserver) open the page <em>Devices</em> (Geräte). The menu at the end of every row has <em>Switch on</em> (Einschalten), <em>Restart</em> (Neu starten), <em>Switch off</em> (Ausschalten) and <em>Load update now</em> (Update jetzt laden).</p>\n<p>The menu in the bar at the top is for all devices shown, for example one room.</p>"),
                    "shots": [{
                        "img": "power-menu", "src": "app-geraete-menue", "crop": ["window", 260, 0, 990, 420],
                        "alt": ("Die Seite Geräte der App Schulserver mit dem geöffneten Menü eines Geräts: Einschalten, Neu starten, Ausschalten, Update jetzt laden.",
                                "The page Geräte of the app Schulserver with a device's menu open: Einschalten, Neu starten, Ausschalten, Update jetzt laden."),
                        "caption": ("Das Menü am Ende der Zeile.", "The menu at the end of the row."),
                    }],
                },
                {
                    "id": "notice", "title": (
                                        "Das Gerät kündigt den Neustart an",
                                        "The device announces the restart"),
                    "text": (
                        "<p>Vor dem Neustart und vor dem Ausschalten zeigt das Gerät 60 Sekunden lang einen Hinweis. In dieser Zeit lässt sich die Arbeit speichern.</p>",
                        "<p>Before a restart and before switching off the device shows a notice for 60 seconds. This is the time to save your work.</p>"),
                    "shots": [{
                        "img": "power-notice", "src": "pupil-neustart-hinweis", "crop": [690, 0, 540, 130],
                        "alt": ("Benachrichtigung auf dem Gerät: Neustart in 60 Sekunden. Bitte die Arbeit speichern.",
                                "Notification on the device: Neustart in 60 Sekunden. Bitte die Arbeit speichern (restart in 60 seconds, please save your work)."),
                        "caption": ("Die Benachrichtigung auf dem Gerät.", "The notification on the device."),
                    }],
                },
            ],
            "callout": (
                "<p>Einschalten geht nur mit Netzwerkkabel und mit Wake-on-LAN in der Firmware des Geräts. Alle Befehle erreichen nur Geräte im Netzwerk des Schulservers.</p>",
                "<p>Switching on works only with a network cable and with Wake-on-LAN in the device's firmware. All commands reach only devices in the school server's network.</p>"),
        },
    ],
}
