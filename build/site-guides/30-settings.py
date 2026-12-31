PAGE = {
    "path": "server/settings/", "order": 30,
    "nav": ("Einstellungen verteilen, Server wechseln", "Distribute settings, change server"),
    "summary": (
        "WLAN, Apps, Desktop und Admin-Passwort einmal am Schulserver ändern, für alle Geräte. Mit allen Geräten auf einen neuen Schulserver umziehen.",
        "Change Wi-Fi, apps, desktop and the admin password once on the school server, for all devices. Move with all devices to a new school server."),
    "title": ("Einstellungen verteilen und Server wechseln – Goldfish OS", "Distribute settings and change the server – Goldfish OS"),
    "description": (
        "Der Schulserver von Goldfish OS gibt seine Einstellungen an alle verbundenen Geräte weiter. Die Seite zeigt auch, wie die Geräte auf einen neuen Schulserver umziehen.",
        "The school server of Goldfish OS hands its settings to all connected devices. The page also shows how the devices move to a new school server."),
    "h1": ("Einmal ändern, <em>überall gültig</em>.", "Change once, <em>valid everywhere</em>."),
    "lead": (
        "Die verbundenen Geräte holen sich die Einstellungen vom Schulserver. Der Installations-Stick muss nicht mehr an jedes Gerät.",
        "The connected devices fetch the settings from the school server. The installer stick no longer has to go to every device."),
    "sections": [
        {
            "id": "distribute", "eyebrow": ("Einstellungen verteilen", "Distribute settings"),
            "heading": ("In drei Schritten", "In three steps"),
            "steps": [
                {
                    "id": "set", "title": (
                                     "Den Schulserver einstellen",
                                     "Set up the school server"),
                    "text": (
                        "<p>Der Schulserver verteilt seine eigenen Einstellungen. Sie lassen sich in seiner <em>Geräte-Einrichtung</em> ändern oder dort auf der Seite <em>USB-Stick</em> von einem Stick übernehmen.</p>\n<p>Verteilt werden WLAN, Apps, Lesezeichen, Hintergrundbild, Stil und Akzentfarbe, Räume mit Druckern, Netzlaufwerke, der Schulschlüssel, das Admin-Passwort, ob die Geräte für einen neuen Tag neu starten und ob sie <a href=\"../../config/desktop/\">vergessene Dateien</a> nach dem Abmelden ein paar Tage aufheben.</p>\n<p>Die Seite <em>Räume</em> sucht auf dem Schulserver Drucker, gibt sie frei und ordnet sie Räumen zu. Mit dem Schalter <em>Nur freigegebene Drucker</em> erscheint auf den Geräten kein anderer Drucker aus dem Netz.</p>",
                        "<p>The school server distributes its own settings. Change them in its <em>Device setup</em>, or apply them there from a stick on the page <em>USB stick</em> (USB-Stick).</p>\n<p>It distributes Wi-Fi, apps, bookmarks, wallpaper, style and accent colour, rooms with printers, network drives, the school key, the admin password, whether the devices restart for a new day and whether they keep <a href=\"../../config/desktop/\">forgotten files</a> for a few days after signing out.</p>\n<p>On the school server the page <em>Rooms</em> (Räume) looks for printers, releases them and assigns them to rooms. With the switch <em>Only released printers</em> (Nur freigegebene Drucker) the devices show no other printer of the network.</p>"),
                },
                {
                    "id": "switch", "title": (
                                        "Verteilen einschalten",
                                        "Turn distribution on"),
                    "text": (
                        "<p>Auf dem Schulserver die <em>Geräte-Einrichtung</em> öffnen. Auf der Seite <em>Server</em> den Schalter <em>Einstellungen verteilen</em> einschalten.</p>",
                        "<p>On the school server open <em>Device setup</em>. On the page <em>Server</em> turn on the switch <em>Distribute settings</em> (Einstellungen verteilen).</p>"),
                    "shots": [{
                        "img": "distribute-on", "src": "distribute-on", "crop": ["window", 350, 44, 640, 596],
                        "alt": ("Geräte-Einrichtung auf dem Server, Seite Server: In der Gruppe Verbundene Geräte ist der Schalter Einstellungen verteilen an.",
                                "Device setup on the server, page Server: in the group of connected devices the switch Einstellungen verteilen is on."),
                        "caption": ("<em>Einstellungen verteilen</em> ist an.", "<em>Distribute settings</em> is on."),
                    }],
                },
                {
                    "id": "arrive", "title": (
                                        "Die Geräte holen die Einstellungen",
                                        "The devices fetch the settings"),
                    "text": (
                        "<p>Jedes verbundene Gerät holt die Einstellungen beim nächsten Start und bei jeder Updatesuche. Die Seite <em>Server</em> des Geräts zeigt, wann es sie übernommen hat.</p>\n<p>Name, Raum, Platz und Rollen des Geräts ändern sich nicht.</p>",
                        "<p>Every connected device fetches the settings at its next start and at every update check. The page <em>Server</em> of the device shows when it applied them.</p>\n<p>The device's name, room, seat and roles do not change.</p>"),
                    "shots": [{
                        "img": "settings-applied", "src": "settings-applied", "crop": ["window", 350, 44, 640, 596],
                        "alt": ("Geräte-Einrichtung auf einem Gerät, Seite Server: Verbunden mit r12-01, darunter die Zeile Einstellungen des Servers, übernommen heute mit Uhrzeit.",
                                "Device setup on a device, page Server: connected with r12-01, below it the row Einstellungen des Servers (settings of the server), taken over today with the time."),
                        "caption": ("Auf dem Gerät: <em>Einstellungen des Servers</em>, übernommen heute.", "On the device: <em>Settings of the server</em> (Einstellungen des Servers), taken over today."),
                    }],
                },
            ],
        },
        {
            "id": "change", "eyebrow": (
                                "Server wechseln",
                                "Change the server"),
            "heading": (
                "Mit allen Geräten auf einen neuen Schulserver",
                "With all devices to a new school server"),
            "fork": True,
            "steps": [
                {
                    "id": "backup", "title": (
                                        "Die Sicherung auf den neuen Schulserver bringen",
                                        "Bring the backup onto the new school server"),
                    "text": (
                        "<p>Auf dem alten Schulserver auf <em>Sicherung erstellen</em> klicken. Auf dem neuen Gerät den Schalter <em>Schulserver</em> einschalten und auf <em>Aus Sicherung wiederherstellen</em> klicken.</p>\n<p>Danach kennt der neue Schulserver alle Geräte, Konten und Gruppen. War <em>Mit Dateien</em> eingeschaltet, hat er auch alle Dateien.</p>\n<p><a href=\"{server}backup/\">Mehr zur Sicherung</a></p>",
                        "<p>On the old school server click <em>Create backup</em> (Sicherung erstellen). On the new device turn on the switch <em>School server</em> (Schulserver) and click <em>Restore from backup</em> (Aus Sicherung wiederherstellen).</p>\n<p>After that the new school server knows all devices, accounts and groups. If <em>With files</em> (Mit Dateien) was on, it also has all files.</p>\n<p><a href=\"{server}backup/\">More about the backup</a></p>"),
                },
                {
                    "id": "announce", "title": ("Den Wechsel ankündigen", "Announce the change"),
                    "text": (
                        "<p>Auf dem alten Schulserver auf <em>Server wechseln …</em> klicken und die Adresse des neuen eingeben.</p>\n<p>Der Dialog zeigt einen Code. Ihn mit dem Code auf dem neuen Schulserver vergleichen. Stimmt er, auf <em>Wechsel ankündigen</em> klicken.</p>",
                        "<p>On the old school server click <em>Change server …</em> (Server wechseln …) and enter the address of the new one.</p>\n<p>The dialog shows a code. Compare it with the code on the new school server. If it is the same, click <em>Announce change</em> (Wechsel ankündigen).</p>"),
                    "shots": [
                        {
                            "img": "change-dialog", "src": "change-dialog", "crop": ["window", 260, 0, 820, 640],
                            "alt": ("Dialog Ist das der richtige Server? mit der Adresse des neuen Servers, seinem Code zum Vergleichen und den Knöpfen Wechsel ankündigen und Abbrechen.",
                                    "The dialog Ist das der richtige Server? with the address of the new server, its code to compare and the buttons Wechsel ankündigen and Abbrechen."),
                            "caption": ("Derselbe Code wie auf dem neuen Server?", "The same code as on the new server?"),
                        },
                        {
                            "img": "change-announced", "src": "change-announced", "crop": ["window", 350, 44, 640, 596],
                            "alt": ("Geräte-Einrichtung auf dem alten Server: In der Gruppe Verbundene Geräte steht Wechsel zu 192.168.77.13 angekündigt, daneben der Knopf Zurücknehmen.",
                                    "Device setup on the old server: in the group of connected devices it says Wechsel zu 192.168.77.13 angekündigt (change announced), next to it the button Zurücknehmen (withdraw)."),
                            "caption": (
                                "Angekündigt. <em>Zurücknehmen</em> macht es rückgängig.",
                                "Announced. <em>Withdraw</em> (Zurücknehmen) undoes it."),
                        },
                    ],
                },
                {
                    "id": "move", "title": ("Die Geräte ziehen um", "The devices move"),
                    "text": (
                        "<p>Jedes Gerät wechselt, wenn es sich das nächste Mal beim alten Schulserver meldet. Dafür muss es den neuen Schulserver erreichen. Der neue Schulserver muss den angekündigten Code haben und das Gerät kennen.</p>\n<p>Sonst bleibt das Gerät beim alten Schulserver und nennt den Grund.</p>",
                        "<p>Every device changes the next time it reports to the old school server. For that it must reach the new school server. The new school server must have the announced code and know the device.</p>\n<p>Otherwise the device stays with the old school server and names the reason.</p>"),
                    "shots": [
                        {
                            "img": "change-pending", "src": "change-pending", "crop": ["window", 350, 44, 640, 656],
                            "alt": ("Geräte-Einrichtung auf einem Gerät: Verbunden mit r12-01, darunter mit einem Warnzeichen Serverwechsel zu 192.168.77.13 und der Grund, warum er noch nicht geklappt hat.",
                                    "Device setup on a device: connected with r12-01, below it with a warning sign Serverwechsel zu 192.168.77.13 (server change) and the reason why it has not worked yet."),
                            "caption": ("Noch beim alten Server, mit dem Grund.", "Still with the old server, with the reason."),
                        },
                        {
                            "img": "after-change", "src": "after-change", "crop": ["window", 350, 44, 640, 596],
                            "alt": ("Geräte-Einrichtung auf demselben Gerät nach dem Wechsel: Verbunden mit r13-01.",
                                    "Device setup on the same device after the change: connected with r13-01."),
                            "caption": ("Umgezogen: <em>Verbunden mit r13-01</em>.", "Moved: <em>Connected with r13-01</em> (Verbunden mit r13-01)."),
                        },
                    ],
                },
            ],
            "callout": (
                "<p>Ein Gerät, das während des ganzen Wechsels ausgeschaltet war, wird mit dem neuen Schulserver <a href=\"{server}connect/#by-hand\">von Hand verbunden</a>.</p>",
                "<p>A device that was off during the whole change is <a href=\"{server}connect/#by-hand\">connected by hand</a> with the new school server.</p>"),
        },
    ],
}
