PAGE = {
    "path": "server/classroom/", "order": 70,
    "nav": ("Klassenraum mit Anmeldung, Geräte schalten", "Classroom by sign-in, switching devices"),
    "summary": ("Lehrer:innen öffnen Klassenraum mit ihrer Anmeldung, ohne Admin-Passwort. Der Admin schaltet Geräte aus der Liste ein und aus.",
                "Teachers open the classroom management with their sign-in, without the admin password. The admin switches devices on and off from the list."),
    "title": ("Klassenraum mit Anmeldung und Geräte schalten – Goldfish OS", "Classroom by sign-in and switching devices – Goldfish OS"),
    "description": (
        "Mit dem Schulserver von Goldfish OS öffnen Lehrer:innen die App Klassenraum mit ihrer Anmeldung, und der Admin schaltet Geräte aus der Geräteliste ein, aus oder startet sie neu.",
        "With the school server of Goldfish OS teachers open the app Klassenraum with their sign-in, and the admin switches devices on and off or restarts them from the device list."),
    "h1": ("Klassenraum <em>mit Anmeldung</em>.", "Classroom <em>by sign-in</em>."),
    "lead": ("Mit einem Schulserver bleibt der Schulschlüssel auf dem Server. Lehrer:innen brauchen kein Admin-Passwort mehr, und der Admin schaltet die Geräte vom Schreibtisch aus.",
             "With a school server the school key stays on the server. Teachers no longer need the admin password, and the admin switches the devices from the desk."),
    "sections": [
        {
            "id": "teachers", "eyebrow": ("Im Unterricht", "In the lesson"),
            "heading": ("Klassenraum für Lehrer:innen", "The classroom app for teachers"),
            "steps": [
                {
                    "id": "key", "title": ("Den Schulschlüssel auf den Server", "The school key onto the server"),
                    "tag": ("Admin, einmal", "Admin, once"),
                    "text": (
                        "<p><a href=\"{home}config/classroom/\"><code>classroom.json</code></a> auf dem Schulserver übernehmen (<em>Geräte-Einrichtung</em>, Seite <em>USB-Stick</em>). Die anderen Geräte bekommen vom Server, was sie brauchen; der Schlüssel selbst bleibt dort.</p>",
                        "<p>Read <a href=\"{home}config/classroom/\"><code>classroom.json</code></a> on the school server (<em>Device setup</em>, page <em>USB-Stick</em>). The other devices get what they need from the server; the key itself stays there.</p>"),
                },
                {
                    "id": "open", "title": ("Anmelden, Klassenraum öffnen", "Sign in, open Klassenraum"),
                    "text": (
                        "<p>Als Lehrer:in in <strong>Meine Dateien</strong> anmelden, dann <strong>Klassenraum</strong> öffnen: Die Bildschirme des Raums erscheinen, ohne Admin-Passwort.</p>\n<p>Das gilt bis zur Abmeldung, längstens bis Mitternacht. Schüler:innen bekommen die Berechtigung nie.</p>",
                        "<p>Sign in to <strong>Meine Dateien</strong> as a teacher, then open <strong>Klassenraum</strong>: the screens of the room appear, without the admin password.</p>\n<p>This holds until sign-out, at most until midnight. Pupils never get the permission.</p>"),
                    "shots": [{
                        "img": "classroom-teacher", "src": "klassenraum-lehrerin", "crop": ["window", 0, 0, 1180, 270],
                        "alt": ("Die App Klassenraum auf dem Gerät einer angemeldeten Lehrerin: die Bildschirme zweier Geräte des Raums r12, oben die Knöpfe Alle entsperren und Alle sperren.",
                                "The app Klassenraum on the device of a signed-in teacher: the screens of two devices of room r12, at the top the buttons Alle entsperren and Alle sperren."),
                        "caption": ("<em>Klassenraum</em>, geöffnet mit der Anmeldung.", "<em>Klassenraum</em>, opened by sign-in."),
                    }],
                },
                {
                    "id": "lock", "title": ("Sperren wie gewohnt", "Lock as usual"),
                    "text": (
                        "<p><em>Alle sperren</em> sperrt die Bildschirme der Klasse. Alles Weitere steht unter <a href=\"{home}classroom/\">Klassenraum</a>.</p>",
                        "<p><em>Alle sperren</em> (lock all) locks the screens of the class. Everything else is under <a href=\"{home}classroom/\">Classroom management</a>.</p>"),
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
                        "<p>In der App <strong>Schulserver</strong>, Seite <em>Geräte</em>, am Ende der Zeile: <em>Einschalten</em>, <em>Neu starten</em>, <em>Ausschalten</em> und <em>Update jetzt laden</em>.</p>\n<p>Das Menü oben in der Leiste gilt für alle angezeigten Geräte, zum Beispiel für einen Raum.</p>",
                        "<p>In the app <strong>Schulserver</strong>, page <em>Geräte</em>, at the end of the row: <em>Einschalten</em> (switch on), <em>Neu starten</em> (restart), <em>Ausschalten</em> (switch off) and <em>Update jetzt laden</em> (load update now).</p>\n<p>The menu in the bar at the top is for all devices shown, for example one room.</p>"),
                    "shots": [{
                        "img": "power-menu", "src": "app-geraete-menue", "crop": ["window", 260, 0, 990, 420],
                        "alt": ("Die Seite Geräte der App Schulserver mit dem geöffneten Menü eines Geräts: Einschalten, Neu starten, Ausschalten, Update jetzt laden.",
                                "The page Geräte of the app Schulserver with a device's menu open: Einschalten, Neu starten, Ausschalten, Update jetzt laden."),
                        "caption": ("Das Menü am Ende der Zeile.", "The menu at the end of the row."),
                    }],
                },
                {
                    "id": "notice", "title": ("Das Gerät kündigt es an", "The device announces it"),
                    "text": (
                        "<p>Vor einem Neustart oder dem Ausschalten zeigt das Gerät 60 Sekunden lang einen Hinweis: Zeit zum Speichern.</p>",
                        "<p>Before a restart or switching off the device shows a notice for 60 seconds: time to save.</p>"),
                    "shots": [{
                        "img": "power-notice", "src": "pupil-neustart-hinweis", "crop": [690, 0, 540, 130],
                        "alt": ("Benachrichtigung auf dem Gerät: Neustart in 60 Sekunden. Bitte die Arbeit speichern.",
                                "Notification on the device: Neustart in 60 Sekunden. Bitte die Arbeit speichern (restart in 60 seconds, please save your work)."),
                        "caption": ("Die Benachrichtigung auf dem Gerät.", "The notification on the device."),
                    }],
                },
            ],
            "callout": (
                "<p>Einschalten braucht Wake-on-LAN in der Firmware des Geräts und ein Netzwerkkabel. Alles geht nur für Geräte im Netz des Servers.</p>",
                "<p>Switching on needs Wake-on-LAN in the device's firmware and a network cable. Everything works only for devices in the server's network.</p>"),
        },
    ],
}
