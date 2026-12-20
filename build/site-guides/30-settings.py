PAGE = {
    "path": "server/settings/", "order": 30,
    "nav": ("Einstellungen verteilen, Server wechseln", "Distribute settings, change server"),
    "summary": ("WLAN, Apps, Desktop und Admin-Passwort einmal am Server ändern, für alle Geräte. Und mit allen auf einen neuen Server umziehen.",
                "Change Wi-Fi, apps, desktop and the admin password once on the server, for all devices. And move with all of them to a new server."),
    "title": ("Einstellungen verteilen und Server wechseln – Goldfish OS", "Distribute settings and change the server – Goldfish OS"),
    "description": (
        "Der Schulserver von Goldfish OS gibt seine Einstellungen an alle verbundenen Geräte weiter. So geht es, und so ziehen die Geräte auf einen neuen Server um.",
        "The school server of Goldfish OS hands its settings to all connected devices. How to do it, and how the devices move to a new server."),
    "h1": ("Einmal ändern, <em>überall gültig</em>.", "Change once, <em>valid everywhere</em>."),
    "lead": ("Was am Server eingestellt ist, holen sich die verbundenen Geräte selbst. Niemand läuft mehr mit dem Stick durch die Schule.",
             "The connected devices fetch what is set on the server. Nobody walks through the school with the stick any more."),
    "sections": [
        {
            "id": "distribute", "eyebrow": ("Einstellungen verteilen", "Distribute settings"),
            "heading": ("In drei Schritten", "In three steps"),
            "steps": [
                {
                    "id": "set", "title": ("Den Server einstellen", "Set up the server"),
                    "text": (
                        "<p>Der Server gibt seine eigenen Einstellungen weiter. In seiner <em>Geräte-Einrichtung</em> ändern oder mit <em>Vom Stick einlesen</em> übernehmen.</p>\n<p>Verteilt werden WLAN, Apps, Lesezeichen und Hintergrundbild, Räume mit Druckern, Netzlaufwerke, Klassenraum und das Admin-Passwort.</p>",
                        "<p>The server hands on its own settings. Change them in its <em>Device setup</em> or take them over with <em>Vom Stick einlesen</em> (read from stick).</p>\n<p>Distributed are Wi-Fi, apps, bookmarks and wallpaper, rooms with printers, network drives, classroom management and the admin password.</p>"),
                },
                {
                    "id": "switch", "title": ("Verteilen anschalten", "Turn distribution on"),
                    "text": (
                        "<p>Auf dem Server in der <em>Geräte-Einrichtung</em>, Seite <em>Server</em>, den Schalter <em>Einstellungen verteilen</em> anschalten.</p>",
                        "<p>On the server in <em>Device setup</em>, page <em>Server</em>, turn on the switch <em>Einstellungen verteilen</em> (distribute settings).</p>"),
                    "shots": [{
                        "img": "distribute-on", "src": "distribute-on", "crop": ["window", 350, 44, 640, 596],
                        "alt": ("Geräte-Einrichtung auf dem Server, Seite Server: In der Gruppe Verbundene Geräte ist der Schalter Einstellungen verteilen an.",
                                "Device setup on the server, page Server: in the group of connected devices the switch Einstellungen verteilen is on."),
                        "caption": ("<em>Einstellungen verteilen</em> ist an.", "<em>Einstellungen verteilen</em> is on."),
                    }],
                },
                {
                    "id": "arrive", "title": ("Die Geräte holen sie sich", "The devices fetch them"),
                    "text": (
                        "<p>Beim nächsten Start und bei jeder Updatesuche. Die Seite <em>Server</em> des Geräts zeigt, wann es die Einstellungen übernommen hat.</p>\n<p>Name, Raum, Platz und Rollen eines Geräts bleiben, wie sie sind.</p>",
                        "<p>At the next start and at every update check. The page <em>Server</em> of the device shows when it took the settings over.</p>\n<p>A device's name, room, seat and roles stay as they are.</p>"),
                    "shots": [{
                        "img": "settings-applied", "src": "settings-applied", "crop": ["window", 350, 44, 640, 596],
                        "alt": ("Geräte-Einrichtung auf einem Gerät, Seite Server: Verbunden mit r12-01, darunter die Zeile Einstellungen des Servers, übernommen heute mit Uhrzeit.",
                                "Device setup on a device, page Server: connected with r12-01, below it the row Einstellungen des Servers (settings of the server), taken over today with the time."),
                        "caption": ("Auf dem Gerät: <em>Einstellungen des Servers</em>, übernommen heute.", "On the device: <em>Einstellungen des Servers</em>, taken over today."),
                    }],
                },
            ],
        },
        {
            "id": "change", "eyebrow": ("Server wechseln", "Change the server"),
            "heading": ("Mit allen Geräten auf einen neuen Server", "With all devices to a new server"),
            "fork": True,
            "steps": [
                {
                    "id": "backup", "title": ("Sicherung vom alten auf den neuen Server", "Backup from the old to the new server"),
                    "text": (
                        "<p>Auf dem alten Server <em>Sicherung erstellen</em>, auf dem neuen den Schalter <em>Schulserver</em> anschalten und <em>Aus Sicherung wiederherstellen</em>. So kennt der neue Server alle Geräte, Konten und Gruppen, mit <em>Mit Dateien</em> auch alle Dateien.</p>\n<p><a href=\"{server}backup/\">Mehr zur Sicherung</a></p>",
                        "<p>On the old server <em>Sicherung erstellen</em> (create backup), on the new one turn on the switch <em>Schulserver</em> and <em>Aus Sicherung wiederherstellen</em> (restore from backup). Now the new server knows all devices, accounts and groups, with <em>Mit Dateien</em> (with files) also all files.</p>\n<p><a href=\"{server}backup/\">More about the backup</a></p>"),
                },
                {
                    "id": "announce", "title": ("Den Wechsel ankündigen", "Announce the change"),
                    "text": (
                        "<p>Auf dem alten Server <em>Server wechseln …</em> wählen und die Adresse des neuen eingeben.</p>\n<p>Den Code mit dem auf dem neuen Server vergleichen, dann <em>Wechsel ankündigen</em>.</p>",
                        "<p>On the old server choose <em>Server wechseln …</em> (change server) and enter the address of the new one.</p>\n<p>Compare the code with the one on the new server, then <em>Wechsel ankündigen</em> (announce change).</p>"),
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
                            "caption": ("Angekündigt; <em>Zurücknehmen</em> macht es rückgängig.", "Announced; <em>Zurücknehmen</em> undoes it."),
                        },
                    ],
                },
                {
                    "id": "move", "title": ("Die Geräte ziehen um", "The devices move"),
                    "text": (
                        "<p>Jedes Gerät wechselt bei seiner nächsten Meldung, aber nur, wenn es den neuen Server erreicht, der den angekündigten Code hat und das Gerät kennt.</p>\n<p>Sonst bleibt es beim alten Server und sagt, warum.</p>",
                        "<p>Every device changes at its next report, but only if it reaches the new server, which has the announced code and knows the device.</p>\n<p>Otherwise it stays with the old server and says why.</p>"),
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
                            "caption": ("Umgezogen: <em>Verbunden mit r13-01</em>.", "Moved: <em>Verbunden mit r13-01</em>."),
                        },
                    ],
                },
            ],
            "callout": (
                "<p>Ein Gerät, das während des ganzen Wechsels aus war, wird am neuen Server <a href=\"{server}connect/#by-hand\">von Hand verbunden</a>.</p>",
                "<p>A device that was off during the whole change is <a href=\"{server}connect/#by-hand\">connected by hand</a> with the new server.</p>"),
        },
    ],
}
