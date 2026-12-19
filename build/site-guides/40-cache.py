PAGE = {
    "path": "server/cache/", "order": 40,
    "nav": ("Updates zwischenspeichern", "Cache updates"),
    "summary": ("Ein Gerät pro Raum hält System und Apps bereit. Die Internetleitung der Schule bleibt frei.",
                "One device per room keeps the system and the apps ready. The school's internet line stays free."),
    "title": ("Updates zwischenspeichern – Goldfish OS", "Cache updates – Goldfish OS"),
    "description": (
        "Ein Goldfish-Gerät als Zwischenspeicher für das System und die Apps: anschalten, wie die Geräte ihn finden und was der Webfilter der Schule durchlassen muss.",
        "A Goldfish device as cache for the system and the apps: turning it on, how the devices find it and what the school's web filter must let through."),
    "h1": ("Updates <em>nur einmal</em> herunterladen.", "Download updates <em>only once</em>."),
    "lead": ("Ein Zwischenspeicher lädt System und Apps einmal aus dem Internet. Die anderen Geräte holen sie von ihm, im eigenen Netz.",
             "A cache downloads the system and the apps from the internet once. The other devices get them from it, in the school's own network."),
    "sections": [
        {
            "id": "steps", "eyebrow": ("Schritt für Schritt", "Step by step"),
            "heading": ("Anschalten, fertig", "Turn it on, done"),
            "steps": [
                {
                    "id": "on", "title": ("Den Schalter anschalten", "Turn on the switch"),
                    "text": (
                        "<p>Auf dem Gerät, das zwischenspeichern soll: <em>Geräte-Einrichtung</em>, Seite <em>Server</em>, <em>Updates zwischenspeichern</em>.</p>\n<p>Am besten eines pro Raum, das im Unterricht an ist. Darunter steht, wie viel Platz belegt ist.</p>",
                        "<p>On the device that is to cache: <em>Device setup</em>, page <em>Server</em>, <em>Updates zwischenspeichern</em> (cache updates).</p>\n<p>Best one per room that is on during lessons. Below it you see how much space is used.</p>"),
                    "shots": [{
                        "img": "cache-on", "src": "cache-on", "crop": ["window", 350, 44, 640, 596],
                        "alt": ("Geräte-Einrichtung, Seite Server: Der Schalter Updates zwischenspeichern ist an, darunter die Zeile Belegt mit der Größe.",
                                "Device setup, page Server: the switch Updates zwischenspeichern is on, below it the row Belegt (used) with the size."),
                        "caption": ("<em>Updates zwischenspeichern</em> ist an.", "<em>Updates zwischenspeichern</em> is on."),
                    }],
                },
                {
                    "id": "find", "title": ("Die Geräte finden ihn selbst", "The devices find it by themselves"),
                    "text": (
                        "<p>Verbundene Geräte bekommen die Liste vom Schulserver. Sie nehmen den Zwischenspeicher im eigenen Raum zuerst, dann die anderen, zuletzt das Internet.</p>",
                        "<p>Connected devices get the list from the school server. They use the cache in their own room first, then the others, last the internet.</p>"),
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
                        "<p>Die Seite <em>Server</em> des Schulservers listet jeden Zwischenspeicher mit seinem Raum.</p>",
                        "<p>The page <em>Server</em> of the school server lists every cache with its room.</p>"),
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
                        "<p>Mit <code>server.json</code> auf den Geräten finden sie die Zwischenspeicher über den Schlüssel, auch wenn kein Schulserver läuft.</p>",
                        "<p>With <code>server.json</code> on the devices they find the caches by the key, even when no school server runs.</p>"),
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
                    "text": ("<p>Das Systemabbild und alle Apps von Flathub und FlatPark. Auch Concat kommt vollständig von dort: Seine Zusatzdaten holt der Zwischenspeicher einmal beim Anbieter. Antwortet kein Zwischenspeicher, lädt das Gerät wie bisher aus dem Internet.</p>",
                             "<p>The system image and all apps from Flathub and FlatPark. Concat comes completely from it too: the cache fetches its extra data once from the publisher. If no cache answers, the device downloads from the internet as before.</p>"),
                },
                {
                    "title": ("Webfilter", "Web filter"),
                    "text": ("<p>Nur das Gerät mit dem Zwischenspeicher braucht die <a href=\"https://github.com/wi-wissen/goldfish-os#school-web-filter\" hreflang=\"en\">Hosts des Systems und der Apps</a>. Für Concat gehören <code>github.com</code> und <code>release-assets.githubusercontent.com</code> dazu. Die anderen Geräte brauchen keinen Zugang zu GitHub.</p>",
                             "<p>Only the cache device needs the <a href=\"https://github.com/wi-wissen/goldfish-os#school-web-filter\">hosts of the system and the apps</a>. For Concat these include <code>github.com</code> and <code>release-assets.githubusercontent.com</code>. The other devices need no access to GitHub.</p>"),
                },
                {
                    "title": ("Ausschalten", "Turning it off"),
                    "text": ("<p>Der Schalter aus beendet den Dienst; die gespeicherten Daten bleiben für das nächste Mal.</p>",
                             "<p>Turning the switch off stops the service; the stored data stays for the next time.</p>"),
                },
            ],
        },
    ],
}
