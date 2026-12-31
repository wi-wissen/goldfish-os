PAGE = {
    "path": "server/cache/", "order": 40,
    "nav": ("Updates zwischenspeichern", "Cache updates"),
    "summary": ("Ein Gerät pro Raum hält System und Apps bereit. Die Internetleitung der Schule bleibt frei.",
                "One device per room keeps the system and the apps ready. The school's internet line stays free."),
    "title": ("Updates zwischenspeichern – Goldfish OS", "Cache updates – Goldfish OS"),
    "description": (
        "Ein Goldfish-Gerät als Zwischenspeicher für System und Apps: einschalten, wie die Geräte ihn finden und was der Webfilter der Schule durchlassen muss.",
        "A Goldfish device as cache for the system and the apps: turning it on, how the devices find it and what the school's web filter must let through."),
    "h1": ("Updates <em>nur einmal</em> herunterladen.", "Download updates <em>only once</em>."),
    "lead": (
        "Ein Zwischenspeicher lädt System und Apps einmal aus dem Internet. Die anderen Geräte holen sie von ihm, im Netzwerk der Schule.",
        "A cache downloads the system and the apps from the internet once. The other devices get them from it, in the school's network."),
    "sections": [
        {
            "id": "steps", "eyebrow": ("Schritt für Schritt", "Step by step"),
            "heading": (
                "Einschalten, fertig",
                "Turn it on, done"),
            "steps": [
                {
                    "id": "on", "title": (
                                    "Den Schalter einschalten",
                                    "Turn on the switch"),
                    "text": (
                        "<p>Auf dem Gerät, das zwischenspeichern soll, die <em>Geräte-Einrichtung</em> öffnen. Auf der Seite <em>Server</em> den Schalter <em>Updates zwischenspeichern</em> einschalten. Darunter steht, wie viel Speicher belegt ist.</p>\n<p>Am besten pro Raum ein Gerät wählen, das im Unterricht eingeschaltet ist.</p>",
                        "<p>On the device that is to cache open <em>Device setup</em>. On the page <em>Server</em> turn on the switch <em>Cache updates</em> (Updates zwischenspeichern). Below it you see how much space is used.</p>\n<p>Best choose one device per room that is on during lessons.</p>"),
                    "shots": [{
                        "img": "cache-on", "src": "cache-on", "crop": ["window", 350, 44, 640, 596],
                        "alt": ("Geräte-Einrichtung, Seite Server: Der Schalter Updates zwischenspeichern ist an, darunter die Zeile Belegt mit der Größe.",
                                "Device setup, page Server: the switch Updates zwischenspeichern is on, below it the row Belegt (used) with the size."),
                        "caption": ("<em>Updates zwischenspeichern</em> ist an.", "<em>Cache updates</em> is on."),
                    }],
                },
                {
                    "id": "approve", "title": ("Am Schulserver freigeben", "Approve it on the school server"),
                    "text": (
                        "<p>Auf dem Schulserver erscheint der neue Zwischenspeicher in der <em>Geräte-Einrichtung</em> auf der Seite <em>Server</em>. Den Code mit dem auf dem Zwischenspeicher vergleichen und <em>Freigeben</em> wählen. Vorher nutzt ihn kein verbundenes Gerät.</p>",
                        "<p>On the school server the new cache appears in <em>Device setup</em> on the page <em>Server</em>. Compare the code with the one on the cache and choose <em>Approve</em> (Freigeben). Before that no connected device uses it.</p>"),
                },
                {
                    "id": "find", "title": ("Die Geräte finden ihn selbst", "The devices find it by themselves"),
                    "text": (
                        "<p>Verbundene Geräte bekommen die Liste der freigegebenen Zwischenspeicher vom Schulserver. Sie fragen zuerst den Zwischenspeicher im eigenen Raum, dann die anderen und zuletzt das Internet.</p>",
                        "<p>Connected devices get the list of the approved caches from the school server. They ask the cache in their own room first, then the others and last the internet.</p>"),
                    "shots": [{
                        "img": "device-caches", "src": "device-caches", "crop": ["window", 350, 44, 640, 684],
                        "alt": ("Geräte-Einrichtung auf einem Gerät, Seite Server: Verbunden mit r12-01, darunter die Gruppe Zwischenspeicher mit r12-03 im Raum r12 und r21-01 im Raum r21.",
                                "Device setup on a device, page Server: connected with r12-01, below it the group Zwischenspeicher (caches) with r12-03 in room r12 and r21-01 in room r21."),
                        "caption": ("Das Gerät kennt zwei Zwischenspeicher.", "The device knows two caches."),
                    }],
                },
                {
                    "id": "server", "title": ("Der Schulserver zeigt alle", "The school server shows all"),
                    "text": (
                        "<p>Auf dem Schulserver zeigt die Seite <em>Server</em> jeden Zwischenspeicher mit seinem Raum. Eine Freigabe lässt sich dort zurücknehmen.</p>",
                        "<p>On the school server the page <em>Server</em> shows every cache with its room. An approval can be taken back there.</p>"),
                    "shots": [{
                        "img": "server-caches", "src": "server-caches", "crop": ["window", 350, 44, 640, 601],
                        "alt": ("Geräte-Einrichtung auf dem Schulserver, Seite Server: die Gruppe Zwischenspeicher mit r12-03, Raum r12, und r21-01, Raum r21.",
                                "Device setup on the school server, page Server: the group Zwischenspeicher with r12-03, room r12, and r21-01, room r21."),
                        "caption": ("Die <em>Zwischenspeicher</em> der Schule.", "The school's <em>caches</em>."),
                    }],
                },
                {
                    "id": "no-server", "title": ("Auch ohne Schulserver", "Also without a school server"),
                    "tag": ("Optional", "Optional"),
                    "text": (
                        "<p>Geräte mit <code>server.json</code> finden die Zwischenspeicher über den Verbindungsschlüssel. Das gilt für Schulen ohne Schulserver. Mit Schulserver zählt nur dessen Liste.</p>",
                        "<p>Devices with <code>server.json</code> find the caches by the pairing key. This is for schools without a school server. With one, only its list counts.</p>"),
                    "shots": [{
                        "img": "cache-by-key", "src": "cache-by-key", "crop": ["window", 350, 44, 640, 541],
                        "alt": ("Geräte-Einrichtung auf einem Gerät, Seite Server: Nicht verbunden, darunter die Gruppe Zwischenspeicher mit r21-01 und einem Haken.",
                                "Device setup on a device, page Server: not connected, below it the group Zwischenspeicher with r21-01 and a check mark."),
                        "caption": ("Kein Server, aber ein Zwischenspeicher.", "No server, but a cache."),
                    }],
                },
            ],
        },
        {
            "id": "filter", "eyebrow": ("Gut zu wissen", "Good to know"),
            "heading": ("Was durch den Zwischenspeicher geht", "What goes through the cache"),
            "fork": True,
            "cards": [
                {
                    "title": ("System und Apps", "System and apps"),
                    "text": (
                        "<p>Der Zwischenspeicher hält das System-Image und alle Apps der App-Liste bereit, auch selbst ergänzte. Auch was eine App bei der Installation nachlädt, kommt von ihm. Antwortet kein Zwischenspeicher, lädt das Gerät aus dem Internet.</p>",
                        "<p>The cache keeps the system image and all apps of the app list ready, including those you added. What an app downloads during installation comes from it too. If no cache answers, the device downloads from the internet.</p>"),
                },
                {
                    "title": ("Webfilter", "Web filter"),
                    "text": (
                        "<p>Der Webfilter der Schule muss die <a href=\"https://github.com/wi-wissen/goldfish-os#school-web-filter\" hreflang=\"en\">Hosts des Systems und der Apps</a> nur für das Gerät mit dem Zwischenspeicher durchlassen. Die anderen Geräte brauchen keinen davon.</p>",
                        "<p>The school's web filter must let the <a href=\"https://github.com/wi-wissen/goldfish-os#school-web-filter\">hosts of the system and the apps</a> through only for the cache device. The other devices need none of them.</p>"),
                },
                {
                    "title": ("Ausschalten", "Turning it off"),
                    "text": (
                        "<p>Wird der Schalter ausgeschaltet, endet der Dienst. Die gespeicherten Daten bleiben für das nächste Mal.</p>",
                        "<p>Turning the switch off stops the service. The stored data stays for the next time.</p>"),
                },
            ],
        },
    ],
}
