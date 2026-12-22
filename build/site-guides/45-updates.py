PAGE = {
    "path": "server/updates/", "order": 45,
    "nav": ("Update-Kanäle", "Update channels"),
    "summary": ("Stabil, Test oder eine feste Version: einmal für die Schule einstellen, für einzelne Räume anders.",
                "Stable, test or a fixed version: set it once for the school, differently for single rooms."),
    "title": ("Update-Kanäle – Goldfish OS", "Update channels – Goldfish OS"),
    "description": (
        "Welcher Version die Geräte von Goldfish OS folgen: Stabil, Test oder eine feste Version. Am Schulserver für die ganze Schule und einzelne Räume, ohne Server am Gerät.",
        "Which version the devices of Goldfish OS follow: stable, test or a fixed version. On the school server for the whole school and single rooms, without a server on the device."),
    "h1": ("Jede Schule wählt <em>ihr Tempo</em>.", "Every school picks <em>its pace</em>."),
    "lead": ("Die Geräte holen sich Updates selbst. Der Kanal legt fest, welche Version sie bekommen.",
             "The devices fetch updates by themselves. The channel decides which version they get."),
    "sections": [
        {
            "id": "channels", "eyebrow": ("Die Kanäle", "The channels"),
            "heading": ("Drei Kanäle", "Three channels"),
            "cards": [
                {
                    "title": ("Stabil", "Stable"),
                    "text": ("<p>Versionen, die an echten Rechnern getestet sind. Die Voreinstellung beim stabilen Stick.</p>",
                             "<p>Versions that were tested on real computers. The default of the stable stick.</p>"),
                },
                {
                    "title": ("Test", "Test"),
                    "text": ("<p>Jede neue Version, sobald sie die automatischen Tests in virtuellen Maschinen bestanden hat. Die Voreinstellung beim Stick einer Vorabversion.</p>",
                             "<p>Every new version as soon as it passed the automatic tests in virtual machines. The default of the stick of a pre-release.</p>"),
                },
                {
                    "title": ("Feste Version", "Fixed version"),
                    "text": ("<p>Eine bestimmte Version, zum Beispiel 2026.12.20.1. Die Geräte bleiben bei ihr.</p>",
                             "<p>One particular version, for example 2026.12.20.1. The devices stay with it.</p>"),
                },
            ],
        },
        {
            "id": "server", "eyebrow": ("Mit Schulserver", "With a school server"),
            "heading": ("Am Server einstellen", "Set it on the server"),
            "steps": [
                {
                    "id": "school", "title": ("Kanal der Schule und Ausnahmen", "The school's channel and exceptions"),
                    "text": (
                        "<p>Auf dem Server: <em>Geräte-Einrichtung</em>, Seite <em>Server</em>, Gruppe <em>Updates</em>. Unter <em>Räume mit anderem Kanal</em> einen Raum hinzufügen und seinen Kanal wählen.</p>",
                        "<p>On the server: <em>Device setup</em>, page <em>Server</em>, group <em>Updates</em>. Under <em>Rooms with another channel</em> (Räume mit anderem Kanal) add a room and pick its channel.</p>"),
                    "shots": [{
                        "img": "channel-school", "src": "channel-school", "crop": [790, 470, 600, 285],
                        "alt": ("Geräte-Einrichtung auf dem Server, Seite Server: Gruppe Updates mit Kanal Test, darunter Räume mit anderem Kanal mit Raum r12 auf Version 2026.12.19.7.",
                                "Device setup on the server, page Server: group Updates with channel Test, below it rooms with another channel with room r12 on version 2026.12.19.7."),
                        "caption": ("Die Schule auf <em>Test</em>, Raum r12 bleibt bei einer Version.", "The school on <em>Test</em>, room r12 stays with one version."),
                    }],
                },
                {
                    "id": "devices", "title": ("Die Geräte folgen", "The devices follow"),
                    "text": (
                        "<p>Vor jeder Updatesuche fragen die verbundenen Geräte den Server. Am Gerät ist der Kanal nur zu sehen, nicht zu ändern.</p>",
                        "<p>Before every update check the connected devices ask the server. On the device the channel can only be seen, not changed.</p>"),
                    "shots": [{
                        "img": "channel-from-server", "src": "channel-from-server", "crop": [770, 670, 610, 170],
                        "alt": ("Geräte-Einrichtung auf einem Gerät, Seite Gerät: Gruppe Updates mit Kanal Feste Version und Version 2026.12.19.7, beide nicht änderbar.",
                                "Device setup on a device, page Gerät: group Updates with channel Feste Version and version 2026.12.19.7, neither can be changed."),
                        "caption": ("Auf dem Gerät: der Kanal vom Server.", "On the device: the channel from the server."),
                    }],
                },
                {
                    "id": "list", "title": ("Im Blick behalten", "Keep an eye on it"),
                    "text": (
                        "<p>Die App <em>Schulserver</em> zeigt in <em>Geräte</em> Version und Kanal jedes Geräts.</p>",
                        "<p>The app <strong>School server</strong> shows the version and channel of every device on the page <em>Devices</em> (Geräte).</p>"),
                    "shots": [{
                        "img": "channel-devices", "src": "channel-devices", "crop": ["window", 260, 0, 920, 210],
                        "alt": ("Die App Schulserver, Seite Geräte: Liste mit den Spalten Version und Kanal.",
                                "The app Schulserver, page Geräte: list with the columns Version and Kanal (channel)."),
                        "caption": ("Version und Kanal in der Geräteliste.", "Version and channel in the device list."),
                    }],
                },
            ],
        },
        {
            "id": "alone", "eyebrow": ("Ohne Schulserver", "Without a school server"),
            "heading": ("Am Gerät einstellen", "Set it on the device"),
            "steps": [
                {
                    "id": "device", "title": ("Kanal wählen", "Pick the channel"),
                    "text": (
                        "<p><em>Geräte-Einrichtung</em>, Seite <em>Gerät</em>, Gruppe <em>Updates</em>. Bei <em>Feste Version</em> die Version wählen.</p>\n<p>Für viele Geräte auf einmal: <code>updates</code> in der <a href=\"{home}config/device/\">device.json</a> des Sticks.</p>",
                        "<p><em>Device setup</em>, page <em>Device</em> (Gerät), group <em>Updates</em>. With <em>Fixed version</em> (Feste Version) pick the version.</p>\n<p>For many devices at once: <code>updates</code> in the stick's <a href=\"{home}config/device/\">device.json</a>.</p>"),
                    "shots": [{
                        "img": "channel-fixed", "src": "channel-fixed", "crop": [770, 670, 610, 170],
                        "alt": ("Geräte-Einrichtung, Seite Gerät: Gruppe Updates mit den Auswahlfeldern Kanal (Feste Version) und Version (2026.12.19.8).",
                                "Device setup, page Gerät: group Updates with the choices Kanal (Feste Version) and Version (2026.12.19.8)."),
                        "caption": ("<em>Feste Version</em> mit der Version darunter.", "<em>Fixed version</em> (Feste Version) with the version below it."),
                    }],
                },
            ],
        },
    ],
}
