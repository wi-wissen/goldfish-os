PAGE = {
    "path": "server/connect/", "order": 20,
    "nav": ("Einrichten, Geräte verbinden", "Set up, connect devices"),
    "summary": ("Den Schulserver festlegen, die Geräte verbinden und alle in einer Liste sehen.",
                "Choose the school server, connect the devices and see them all in one list."),
    "title": ("Schulserver einrichten und Geräte verbinden – Goldfish OS", "Set up the school server and connect devices – Goldfish OS"),
    "description": (
        "Den Schulserver von Goldfish OS einrichten: Schlüssel auf den Stick, die Geräte verbinden sich selbst oder von Hand mit dem Code, dazu die Geräteliste mit CSV-Export.",
        "Setting up the school server of Goldfish OS: the key on the stick, devices connect by themselves or by hand with the code, and the device list with its CSV export."),
    "h1": ("Server einrichten, <em>Geräte verbinden</em>.", "Set up the server, <em>connect the devices</em>."),
    "lead": ("Ein Schlüssel auf dem Stick genügt: Der Server übernimmt seine Rolle selbst, die Geräte finden ihn selbst.",
             "One key on the stick is enough: the server takes its role by itself, and the devices find it by themselves."),
    "sections": [
        {
            "id": "steps", "eyebrow": ("Schritt für Schritt", "Step by step"),
            "heading": ("Vom Schlüssel bis zur Geräteliste", "From the key to the device list"),
            "steps": [
                {
                    "id": "key", "title": ("Schlüssel erzeugen, einmal", "Generate the key, once"),
                    "text": (
                        "<p>Im <a href=\"{home}config/server/\">Editor für <code>server.json</code></a> auf <em>Schlüssel erzeugen</em> klicken, den Namen des künftigen Servers eintragen (etwa <code>r12-01</code>) und die Datei auf jeden Stick der Schule legen.</p>\n<p><strong>Der Schlüssel ist geheim:</strong> Den Stick sicher aufbewahren.</p>",
                        "<p>In the <a href=\"{home}config/server/\">editor for <code>server.json</code></a> click <em>Generate key</em>, enter the name of the future server (for example <code>r12-01</code>) and put the file on every stick of the school.</p>\n<p><strong>The key is a secret:</strong> keep the stick in a safe place.</p>"),
                },
                {
                    "id": "server", "title": ("Der Server übernimmt seine Rolle", "The server takes its role"),
                    "text": (
                        "<p>Das Gerät mit dem Namen aus <code>server.json</code> wird beim ersten Start oder nach <em>Übernehmen</em> auf der Seite <em>USB-Stick</em> der <em>Geräte-Einrichtung</em> von selbst zum Schulserver.</p>\n<p>Ohne Namen in der Datei: in der <em>Geräte-Einrichtung</em>, Seite <em>Server</em>, den Schalter <em>Schulserver</em> anschalten.</p>",
                        "<p>The device with the name from <code>server.json</code> becomes the school server by itself, at its first start or after <em>Übernehmen</em> (Apply) on the page <em>USB-Stick</em> of <em>Device setup</em>.</p>\n<p>Without a name in the file: in <em>Device setup</em>, page <em>Server</em>, turn on the switch <em>Schulserver</em>.</p>"),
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
                        "<p>Jedes Gerät mit <code>server.json</code> findet den Server im Netzwerk und verbindet sich: beim Start und bei jeder Updatesuche.</p>\n<p>Ist der Server noch nicht da, versucht es das Gerät später wieder.</p>",
                        "<p>Every device with <code>server.json</code> finds the server in the network and connects: at start and at every update check.</p>\n<p>If the server is not there yet, the device tries again later.</p>"),
                    "shots": [{
                        "img": "device-connected", "src": "device-connected", "crop": ["window", 350, 44, 640, 496],
                        "alt": ("Geräte-Einrichtung auf einem Gerät, Seite Server: Verbunden mit r12-01, darunter der Code des Servers und die im Netzwerk gefundenen Server.",
                                "Device setup on a device, page Server: connected with r12-01, below it the server's code and the servers found in the network."),
                        "caption": ("Auf dem Gerät: <em>Verbunden mit r12-01</em>.", "On the device: <em>Verbunden mit r12-01</em> (connected)."),
                    }],
                },
                {
                    "id": "by-hand", "title": ("Oder von Hand verbinden", "Or connect by hand"),
                    "tag": ("Ohne Schlüssel", "Without the key"),
                    "text": (
                        "<p>Auf dem Gerät in der <em>Geräte-Einrichtung</em>, Seite <em>Server</em>, beim gefundenen Server auf <em>Verbinden</em> klicken.</p>\n<p>Den Code mit dem auf dem Server vergleichen, dann das Admin-Passwort des Servers eingeben.</p>",
                        "<p>On the device in <em>Device setup</em>, page <em>Server</em>, click <em>Verbinden</em> (connect) next to the server found.</p>\n<p>Compare the code with the one on the server, then enter the server's admin password.</p>"),
                    "shots": [{
                        "img": "connect-dialog", "src": "connect-dialog", "crop": ["window", 260, 0, 820, 590],
                        "alt": ("Dialog Ist das der richtige Server? mit dem Namen r12-01, dem Code zum Vergleichen, einem Feld für das Admin-Passwort des Servers und den Knöpfen Abbrechen und Verbinden.",
                                "The dialog Ist das der richtige Server? (is this the right server) with the name r12-01, the code to compare, a field for the server's admin password and the buttons Abbrechen and Verbinden."),
                        "caption": ("Derselbe Code wie auf dem Server? Dann das Admin-Passwort.", "The same code as on the server? Then the admin password."),
                    }],
                },
                {
                    "id": "list", "title": ("Alle Geräte in einer Liste", "All devices in one list"),
                    "text": (
                        "<p>Auf dem Server die App <strong>Schulserver</strong> öffnen: Name, Raum, Platz, zuletzt gesehen, Version und MAC-Adresse jedes Geräts, mit Suche und Filtern.</p>\n<p><em>Als CSV exportieren</em> schreibt die Liste in eine Datei für die Tabellenkalkulation.</p>",
                        "<p>On the server open the app <strong>Schulserver</strong>: name, room, seat, last seen, version and MAC address of every device, with search and filters.</p>\n<p><em>Als CSV exportieren</em> writes the list into a file for a spreadsheet.</p>"),
                    "shots": [{
                        "img": "devices", "src": "devices", "crop": ["window", 260, 0, 920, 210],
                        "alt": ("Die App Schulserver, Seite Geräte: eine Tabelle mit dem Server r12-01 und dem Gerät r12-02, Spalten Name, Raum, Platz, Zuletzt gesehen, Version und MAC-Adresse, darüber Suche, Filter und der Knopf Als CSV exportieren.",
                                "The app Schulserver, page Geräte (devices): a table with the server r12-01 and the device r12-02, columns name, room, seat, last seen, version and MAC address, above it search, filters and the button Als CSV exportieren."),
                        "caption": ("Die Seite <em>Geräte</em> der App Schulserver.", "The page <em>Geräte</em> (devices) of the app Schulserver."),
                    }],
                },
                {
                    "id": "details", "title": ("Ein Gerät genauer ansehen", "Look at one device"),
                    "text": (
                        "<p>Ein Klick auf eine Zeile zeigt Modell, Prozessor, Arbeitsspeicher, Festplatte, Adressen und Version des Geräts.</p>",
                        "<p>A click on a row shows the device's model, processor, memory, disk, addresses and version.</p>"),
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
            "id": "trouble", "eyebrow": ("Wenn es hakt", "If it does not work"),
            "heading": ("Zwei Server mit demselben Schlüssel", "Two servers with the same key"),
            "fork": True,
            "steps": [
                {
                    "id": "two-servers", "title": ("Das Gerät verbindet sich mit keinem", "The device connects with neither"),
                    "text": (
                        "<p>Ist der Schalter <em>Schulserver</em> auf zwei Geräten an, sagt das die Seite <em>Server</em> und nennt beide.</p>\n<p>Auf einem der beiden den Schalter ausschalten.</p>",
                        "<p>If the switch <em>Schulserver</em> is on on two devices, the page <em>Server</em> says so and names both.</p>\n<p>Turn the switch off on one of them.</p>"),
                    "shots": [{
                        "img": "two-servers", "src": "two-servers", "crop": ["window", 350, 44, 640, 566],
                        "alt": ("Geräte-Einrichtung auf einem Gerät, Seite Server: Nicht verbunden, mit dem Hinweis, dass zwei Schulserver den Schlüssel haben, darunter beide Server mit je einem Knopf Verbinden.",
                                "Device setup on a device, page Server: not connected, with the note that two school servers have the key, below it both servers, each with a button Verbinden."),
                        "caption": ("<em>Nicht verbunden</em>: zwei Schulserver gefunden.", "<em>Nicht verbunden</em> (not connected): two school servers found."),
                    }],
                },
            ],
        },
    ],
}
