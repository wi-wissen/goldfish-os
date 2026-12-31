PAGE = {
    "path": "server/connect/", "order": 20,
    "nav": ("Einrichten, Geräte verbinden", "Set up, connect devices"),
    "summary": ("Den Schulserver festlegen, die Geräte verbinden und alle in einer Liste sehen.",
                "Choose the school server, connect the devices and see them all in one list."),
    "title": ("Schulserver einrichten und Geräte verbinden – Goldfish OS", "Set up the school server and connect devices – Goldfish OS"),
    "description": (
        "Den Schulserver von Goldfish OS einrichten: Verbindungsschlüssel auf den Stick legen, Geräte von selbst oder von Hand verbinden, Geräteliste ansehen und als CSV exportieren.",
        "Setting up the school server of Goldfish OS: put the pairing key on the stick, connect devices by themselves or by hand, see the device list and export it as CSV."),
    "h1": ("Server einrichten, <em>Geräte verbinden</em>.", "Set up the server, <em>connect the devices</em>."),
    "lead": (
        "Der Verbindungsschlüssel liegt auf dem Installations-Stick. Damit wird ein Gerät von selbst zum Schulserver, und die anderen Geräte finden ihn von selbst.",
        "The pairing key is on the installer stick. With it one device becomes the school server by itself, and the other devices find it by themselves."),
    "sections": [
        {
            "id": "steps", "eyebrow": ("Schritt für Schritt", "Step by step"),
            "heading": ("Vom Schlüssel bis zur Geräteliste", "From the key to the device list"),
            "steps": [
                {
                    "id": "key", "title": (
                                     "Den Schlüssel einmal erzeugen",
                                     "Generate the key once"),
                    "text": (
                        "<p>Den <a href=\"{home}config/server/\">Editor für <code>server.json</code></a> öffnen und auf <em>Schlüssel erzeugen</em> klicken. Den Namen des künftigen Schulservers eintragen, zum Beispiel <code>r12-01</code>. Die Datei herunterladen und auf jeden Installations-Stick der Schule legen.</p>\n<p><strong>Der Schlüssel ist geheim.</strong> Den Stick sicher aufbewahren.</p>",
                        "<p>Open the <a href=\"{home}config/server/\">editor for <code>server.json</code></a> and click <em>Generate key</em>. Enter the name of the future school server, for example <code>r12-01</code>. Download the file and put it on every installer stick of the school.</p>\n<p><strong>The key is secret.</strong> Keep the stick in a safe place.</p>"),
                },
                {
                    "id": "server", "title": (
                                        "Das Gerät wird zum Schulserver",
                                        "The device becomes the school server"),
                    "text": (
                        "<p>Das Gerät mit dem Namen aus <code>server.json</code> wird von selbst zum Schulserver. Ein neues Gerät wird es beim ersten Start. Ein schon installiertes Gerät wird es nach <em>Übernehmen</em> auf der Seite <em>USB-Stick</em> der <em>Geräte-Einrichtung</em>.</p>\n<p>Steht kein Name in der Datei, in der <em>Geräte-Einrichtung</em> auf der Seite <em>Server</em> den Schalter <em>Schulserver</em> einschalten.</p>",
                        "<p>The device with the name from <code>server.json</code> becomes the school server by itself. A new device does so at its first start. A device that is already installed does so after <em>Apply</em> (Übernehmen) on the page <em>USB stick</em> (USB-Stick) of <em>Device setup</em>.</p>\n<p>If the file has no name, turn on the switch <em>School server</em> (Schulserver) in <em>Device setup</em>, page <em>Server</em>.</p>"),
                    "shots": [{
                        "img": "server-role", "src": "server-role", "crop": ["window", 350, 44, 640, 596],
                        "alt": ("Geräte-Einrichtung auf dem Server, Seite Server: Schalter Schulserver an, darunter der Code zum Vergleichen aus vier Gruppen von vier Zeichen.",
                                "Device setup on the server, page Server: the switch Schulserver is on, below it the code to compare, four groups of four characters."),
                        "caption": ("Der Server zeigt seinen <em>Code zum Vergleichen</em>.", "The server shows its <em>code to compare</em>."),
                    }],
                },
                {
                    "id": "devices", "title": ("Die Geräte verbinden sich selbst", "The devices connect by themselves"),
                    "text": (
                        "<p>Jedes Gerät mit <code>server.json</code> sucht den Schulserver im Netzwerk und verbindet sich mit ihm. Das geschieht beim Start und bei jeder Updatesuche.</p>\n<p>Findet das Gerät den Schulserver nicht, versucht es das beim nächsten Mal wieder.</p>",
                        "<p>Every device with <code>server.json</code> looks for the school server in the network and connects with it. This happens at start and at every update check.</p>\n<p>If the device does not find the school server, it tries again the next time.</p>"),
                    "shots": [{
                        "img": "device-connected", "src": "device-connected", "crop": ["window", 350, 44, 640, 496],
                        "alt": ("Geräte-Einrichtung auf einem Gerät, Seite Server: Verbunden mit r12-01, darunter der Code des Servers und die im Netzwerk gefundenen Server.",
                                "Device setup on a device, page Server: connected with r12-01, below it the server's code and the servers found in the network."),
                        "caption": ("Auf dem Gerät: <em>Verbunden mit r12-01</em>.", "On the device: <em>Connected with r12-01</em> (Verbunden mit r12-01)."),
                    }],
                },
                {
                    "id": "by-hand", "title": ("Oder von Hand verbinden", "Or connect by hand"),
                    "tag": ("Ohne Schlüssel", "Without the key"),
                    "text": (
                        "<p>Auf dem Gerät die <em>Geräte-Einrichtung</em> öffnen. Auf der Seite <em>Server</em> neben dem gefundenen Schulserver auf <em>Verbinden</em> klicken.</p>\n<p>Der Dialog zeigt einen Code. Ihn mit dem Code auf dem Schulserver vergleichen. Stimmt er, das Hauptpasswort des Schulservers eingeben.</p>",
                        "<p>On the device open <em>Device setup</em>. On the page <em>Server</em> click <em>Connect</em> (Verbinden) next to the school server found.</p>\n<p>The dialog shows a code. Compare it with the code on the school server. If it is the same, enter the school server's main password.</p>"),
                    "shots": [{
                        "img": "connect-dialog", "src": "connect-dialog", "crop": ["window", 260, 0, 820, 590],
                        "alt": ("Dialog Ist das der richtige Server? mit dem Namen r12-01, dem Code zum Vergleichen, einem Feld für das Hauptpasswort des Servers und den Knöpfen Abbrechen und Verbinden.",
                                "The dialog Ist das der richtige Server? (is this the right server) with the name r12-01, the code to compare, a field for the server's main password and the buttons Abbrechen and Verbinden."),
                        "caption": ("Derselbe Code wie auf dem Server? Dann das Hauptpasswort.", "The same code as on the server? Then the main password."),
                    }],
                },
                {
                    "id": "list", "title": ("Alle Geräte in einer Liste", "All devices in one list"),
                    "text": (
                        "<p>Auf dem Schulserver die App <strong>Schulserver</strong> öffnen. Die Seite <em>Geräte</em> zeigt für jedes Gerät Name, Raum, Platz, Version und MAC-Adresse und wann es zuletzt gesehen wurde. Die Liste lässt sich durchsuchen und filtern.</p>\n<p><em>Als CSV exportieren</em> speichert die Liste als Datei für die Tabellenkalkulation.</p>",
                        "<p>On the school server open the app <strong>School server</strong>. The page <em>Devices</em> (Geräte) shows name, room, seat, version and MAC address of every device and when it was last seen. You can search and filter the list.</p>\n<p><em>Export as CSV</em> (Als CSV exportieren) saves the list as a file for a spreadsheet.</p>"),
                    "shots": [{
                        "img": "devices", "src": "devices", "crop": ["window", 260, 0, 920, 210],
                        "alt": ("Die App Schulserver, Seite Geräte: eine Tabelle mit dem Server r12-01 und dem Gerät r12-02, Spalten Name, Raum, Platz, Zuletzt gesehen, Version und MAC-Adresse, darüber Suche, Filter und der Knopf Als CSV exportieren.",
                                "The app Schulserver, page Geräte (devices): a table with the server r12-01 and the device r12-02, columns name, room, seat, last seen, version and MAC address, above it search, filters and the button Als CSV exportieren."),
                        "caption": ("Die Seite <em>Geräte</em> der App Schulserver.", "The page <em>Devices</em> of the app School server."),
                    }],
                },
                {
                    "id": "details", "title": ("Ein Gerät genauer ansehen", "Look at one device"),
                    "text": (
                        "<p>Auf eine Zeile klicken. Die App zeigt Modell, Prozessor, Arbeitsspeicher, Festplatte, Adressen und Version des Geräts.</p>",
                        "<p>Click a row. The app shows the device's model, processor, memory, disk, addresses and version.</p>"),
                    "shots": [{
                        "img": "device-details", "src": "device-details", "crop": ["window", 330, 40, 520, 680], "narrow": True,
                        "alt": ("Die Einzelheiten des Geräts r12-02 in der App Schulserver: Raum, Platz, Modell, Hersteller, Prozessor, Arbeitsspeicher, Festplatte, MAC-Adresse, IP-Adresse und Version.",
                                "The details of the device r12-02 in the app Schulserver: room, seat, model, maker, processor, memory, disk, MAC address, IP address and version."),
                        "caption": ("Die Einzelheiten von <code>r12-02</code>.", "The details of <code>r12-02</code>."),
                    }],
                },
            ],
        },
        {
            "id": "lost", "eyebrow": ("Gerät weg", "Device gone"),
            "heading": ("Ein Gerät entfernen", "Remove a device"),
            "steps": [
                {
                    "id": "remove", "title": ("Das Gerät entfernen", "Remove the device"),
                    "text": (
                        "<p>In der App <strong>Schulserver</strong>, Seite <em>Geräte</em>, rechts in der Zeile des Geräts das Menü öffnen und auf <em>Gerät entfernen</em> klicken. Der Schulserver antwortet dem Gerät ab sofort nicht mehr.</p>",
                        "<p>In the app <strong>School server</strong>, page <em>Devices</em> (Geräte), open the menu at the right of the device's row and click <em>Remove device</em> (Gerät entfernen). From now on the school server no longer answers the device.</p>"),
                },
                {
                    "id": "new-keys", "title": ("Verloren oder gestohlen: Schlüssel neu setzen", "Lost or stolen: set the keys anew"),
                    "text": (
                        "<p>Das Gerät kannte Schlüssel der Schule. Die App führt durch die Schritte: Verbindungsschlüssel, Hauptpasswort, Admin-Passwort, Schulschlüssel, WLAN-Passwort. Diese Reihenfolge einhalten.</p>\n<p>Verbundene Geräte holen die neuen Werte selbst, wenn der Schulserver seine <a href=\"{home}server/settings/\">Einstellungen verteilt</a>. Das WLAN-Passwort erst danach in den Access Points ändern. Zuletzt die neuen Dateien auf jeden Installations-Stick legen.</p>",
                        "<p>The device knew keys of the school. The app leads through the steps: pairing key, main password, admin password, school key, Wi-Fi password. Keep this order.</p>\n<p>Connected devices fetch the new values by themselves if the school server <a href=\"{home}server/settings/\">distributes its settings</a>. Only then change the Wi-Fi password in the access points. At the end put the new files on every installer stick.</p>"),
                },
            ],
        },
        {
            "id": "trouble", "eyebrow": ("Wenn es hakt", "If it does not work"),
            "heading": ("Zwei Server mit demselben Schlüssel", "Two servers with the same key"),
            "fork": True,
            "steps": [
                {
                    "id": "two-servers", "title": ("Das Gerät verbindet sich mit keinem", "The device connects with neither"),
                    "text": (
                        "<p>Ist der Schalter <em>Schulserver</em> auf zwei Geräten eingeschaltet, verbindet sich ein Gerät mit keinem der beiden. Seine Seite <em>Server</em> nennt beide Schulserver.</p>\n<p>Auf einem der beiden den Schalter ausschalten.</p>",
                        "<p>If the switch <em>School server</em> is on on two devices, a device connects with neither. Its page <em>Server</em> names both school servers.</p>\n<p>Turn the switch off on one of them.</p>"),
                    "shots": [{
                        "img": "two-servers", "src": "two-servers", "crop": ["window", 350, 44, 640, 566],
                        "alt": ("Geräte-Einrichtung auf einem Gerät, Seite Server: Nicht verbunden, mit dem Hinweis, dass zwei Schulserver den Schlüssel haben, darunter beide Server mit je einem Knopf Verbinden.",
                                "Device setup on a device, page Server: not connected, with the note that two school servers have the key, below it both servers, each with a button Verbinden."),
                        "caption": ("<em>Nicht verbunden</em>: zwei Schulserver gefunden.", "<em>Not connected</em> (Nicht verbunden): two school servers found."),
                    }],
                },
            ],
        },
    ],
}
