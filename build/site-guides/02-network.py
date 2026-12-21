# The network requirements, per level of use, for a school's network
# technician. The internet hosts are not written here: they come from the
# table in the README's section "School web filter" (the list that
# build/required-hosts.py makes at build time, documented there), checked
# against config/; the container images from server/containers.lock; the
# NTP server from the installer; beste.schule from the school server.

import os
import re

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _read(path):
    with open(os.path.join(REPO, path), encoding="utf-8") as f:
        return f.read()


def _env(path):
    values = {}
    for line in _read(path).splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"')
    return values


def _host(url):
    return re.sub(r"^[a-z]+://", "", url).split("/")[0].split(":")[0].lower()


def _code(hosts):
    return ", ".join("<code>" + h + "</code>" for h in hosts)


def _web_filter_rows():
    """[(source, [hosts])] of the table in the README's "School web filter"."""
    text = _read("README.md")
    part = text.split("### School web filter", 1)[1].split("\n## ", 1)[0]
    rows = []
    for line in part.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.startswith("|") or len(cells) != 3 or cells[0] in ("Source", "---"):
            continue
        rows.append((cells[0], re.findall(r"`([^`]+)`", cells[1])))
    if not rows:
        raise SystemExit("site-guides/02-network.py: no host table in the README's section \"School web filter\".")
    return rows


def _internet_hosts():
    """The rows of the hosts table: (hosts, from whom, what for), checked
    against config/ (IMAGE and the .flatpakref sources)."""
    image_host = _host(_env("config/school.env")["IMAGE"])
    refs = {}
    for entry in _read("config/flatpaks.list").splitlines():
        entry = entry.strip()
        if "://" in entry and not entry.startswith("#"):
            ref = _env(os.path.join("config/flatpakrefs", entry.rsplit("/", 1)[-1]))
            refs.setdefault(_host(ref["Url"]), []).append(ref.get("Title") or ref["Name"])
    rows, seen = [], set()
    for source, hosts in _web_filter_rows():
        seen.update(hosts)
        if image_host in hosts:
            what = ("Installation über das Netz, Systemupdates", "installation over the network, system updates")
        elif source.lower().startswith("flathub"):
            what = ('Apps von <a href="https://flathub.org/de">Flathub</a>, Laufzeiten aller Apps',
                    'apps from <a href="https://flathub.org/en">Flathub</a>, runtimes of all apps')
        else:
            names = ", ".join(refs.get(hosts[0], []))
            if "flatpark" in hosts[0]:
                what = ('Apps von <a href="https://flatpark.org/">FlatPark</a>, einer Sammlung, die auch mit KI '
                        'entwickelte Apps aufnimmt' + ("; derzeit " + names if names else ""),
                        'apps from <a href="https://flatpark.org/">FlatPark</a>, a collection that also takes apps '
                        'developed with AI' + ("; at present " + names if names else ""))
            else:
                what = ("App " + names, "app " + names) if names else ("Apps", "apps")
        rows.append([_code(hosts), ("Jedes Gerät, Installer, Zwischenspeicher", "every device, installer, cache"), what])
    missing = [h for h in [image_host, *refs] if h not in seen]
    if missing:
        raise SystemExit("site-guides/02-network.py: the README's table \"School web filter\" lacks "
                         + ", ".join(missing) + " (see build/required-hosts.py).")
    ntp = re.search(r"'pool (\S+) iburst'", _read("installer/rootfs/usr/libexec/goldfish-installer/goldfish-installer"))
    rows.append(["<code>" + ntp.group(1) + "</code> (NTP, UDP <code>123</code>)", ("Installer", "installer"),
                 ("Uhrzeit bei <em>Aus dem Netzwerk installieren</em>", "clock for <em>Install over the network</em>")])
    roles = {"zot": "cache", "nginx": "cache", "samba": "server"}
    registries = {"cache": [], "server": []}
    for line in _read("server/containers.lock").splitlines():
        if "=" in line and not line.startswith("#"):
            name, image = line.split("=", 1)
            host = image.split("/")[0]
            if host not in registries[roles[name]]:
                registries[roles[name]].append(host)
    rows.append([_code(registries["server"]), ("Schulserver", "school server"),
                 ("Container Samba, beim Einschalten der Rolle", "container Samba, when the role is switched on")])
    rows.append([_code(registries["cache"]), ("Zwischenspeicher", "cache"),
                 ("Container zot und nginx, beim Einschalten der Rolle", "containers zot and nginx, when the role is switched on")])
    beste = re.search(r'DEFAULT_URL = "([^"]+)"', _read("server/goldfish_bestschule.py")).group(1)
    rows.append(["<code>" + _host(beste) + "</code>", ("Schulserver", "school server"),
                 ("Import aus beste.schule, nur während des Imports", "import from beste.schule, only while importing")])
    return rows


PRIVATE = "<code>10.0.0.0/8</code>, <code>172.16.0.0/12</code>, <code>192.168.0.0/16</code>, <code>fc00::/7</code>, <code>fe80::/10</code>"
HEAD = [("Richtung", "Direction"), ("Protokoll, Port", "Protocol, port"), ("Wofür", "Purpose")]

PAGE = {
    "path": "install/network/", "order": 2, "group": "install",
    "nav": ("Netzwerk-Voraussetzungen", "Network requirements"),
    "summary": ("Was das Netzwerk der Schule je Ausbaustufe freigeben muss.",
                "What the school's network must allow, per level of use."),
    "title": ("Netzwerk-Voraussetzungen – Goldfish OS", "Network requirements – Goldfish OS"),
    "description": (
        "Ports, Protokolle, Internet-Hosts und Bedingungen an Firewall, VLAN und WLAN für Goldfish OS, je Ausbaustufe: Geräte, Klassenraum, Netzlaufwerke, Schulserver, Zwischenspeicher.",
        "Ports, protocols, internet hosts and conditions for firewall, VLAN and Wi-Fi for Goldfish OS, per level of use: devices, classroom, network drives, school server, caches."),
    "h1": ("Netzwerk-<em>Voraussetzungen</em>", "Network <em>requirements</em>"),
    "lead": ("Für die Netzwerktechnik: was Firewall, VLAN und WLAN je Ausbaustufe zulassen müssen. Die Stufen bauen aufeinander auf.",
             "For the network technician: what firewall, VLAN and Wi-Fi must allow, per level of use. Each level adds to the ones before."),
    "sections": [
        {
            "id": "devices", "eyebrow": ("Stufe 1", "Level 1"),
            "heading": ("Geräte allein", "Devices alone"),
            "table": {"head": HEAD, "rows": [
                [("DHCP-Server → Gerät", "DHCP server → device"), ("DHCP; DHCPv6 in IPv6-Netzen", "DHCP; DHCPv6 in IPv6 networks"),
                 ("Adresse", "Address")],
                [("Gerät → Internet", "Device → internet"), ("HTTPS, TCP <code>443</code>", "HTTPS, TCP <code>443</code>"),
                 ("Installation, System- und App-Updates: <a href=\"#hosts\">Hosts</a>", "Installation, system and app updates: <a href=\"#hosts\">hosts</a>")],
                [("Installer → Internet", "Installer → internet"), ("NTP, UDP <code>123</code>", "NTP, UDP <code>123</code>"),
                 ("Uhrzeit bei <em>Aus dem Netzwerk installieren</em>", "Clock for <em>Install over the network</em>")],
                [("Gerät → Drucker", "Device → printer"), ("IPP, IPPS (driverless)", "IPP, IPPS (driverless)"),
                 ("Drucken", "Printing")],
                [("Gerät ↔ Netzsegment", "Device ↔ network segment"), ("mDNS", "mDNS"),
                 ("Drucker finden, <code>.local</code>-Namen", "Finding printers, <code>.local</code> names")],
                [("Miracast-Beamer → Gerät", "Miracast projector → device"), ("TCP <code>7236</code>, <code>7250</code>", "TCP <code>7236</code>, <code>7250</code>"),
                 ("Bildschirm über das Schulnetz senden", "Sending the screen over the school network")],
                [("Chromecast → Gerät", "Chromecast → device"), ("TCP <code>32768–60999</code>, nur aus privaten Netzen", "TCP <code>32768–60999</code>, from private networks only"),
                 ("Bildschirm an Chromecast", "Screen to a Chromecast")],
            ]},
            "facts": [
                ("Netzwerkkabel, oder WLAN mit WPA2/WPA3-Personal oder offen. WLAN mit Benutzernamen (802.1X, Enterprise) geht nicht. Verborgene SSID geht.",
                 "Network cable, or Wi-Fi with WPA2/WPA3 personal or open. Wi-Fi with user names (802.1X, enterprise) does not work. A hidden SSID works."),
                ("Keine TLS-Inspektion für die <a href=\"#hosts\">Hosts</a>: Die Geräte lehnen fremde Zertifikate ab. Abschalten lässt sich das nicht.",
                 "No TLS inspection for the <a href=\"#hosts\">hosts</a>: the devices reject foreign certificates. This cannot be switched off."),
                ("Ohne NTP muss die Uhr in der Firmware stimmen. Mit falscher Uhr lädt ein Gerät keine Updates.",
                 "Without NTP the firmware clock must be right. With a wrong clock a device downloads no updates."),
                ("Erster Start: etwa 2,5 GB Apps je Gerät. Updates lädt jedes Gerät mit einer zufälligen Verzögerung bis 30 Minuten.",
                 "First start: about 2.5 GB of apps per device. Each device downloads updates after a random delay of up to 30 minutes."),
                ("Drucker per mDNS nur im selben Netzsegment. Mit festen Adressen in <a href=\"{home}config/rooms/\"><code>rooms.json</code></a> auch über Router.",
                 "Printers by mDNS only within one network segment. With fixed addresses in <a href=\"{home}config/rooms/\"><code>rooms.json</code></a> also across routers."),
                ("Eingehend lässt die Firewall der Geräte nur zu, was auf dieser Seite steht.",
                 "Incoming, the devices' firewall allows only what is on this page."),
            ],
        },
        {
            "id": "classroom", "eyebrow": ("Stufe 2", "Level 2"),
            "heading": ("Klassenraum", "Classroom"),
            "intro": ("Die App <a href=\"{classroom}\">Klassenraum</a>: ansehen, steuern, sperren, Bildschirm zeigen, ein- und ausschalten.",
                      "The app <a href=\"{classroom}\">Classroom</a>: view, control, lock, show the screen, switch on and off."),
            "table": {"head": HEAD, "rows": [
                [("Lehrerrechner → Schülergerät", "Teacher PC → pupil device"), ("SSH, TCP <code>47100</code>", "SSH, TCP <code>47100</code>"),
                 ("Alles außer Einschalten, auch Bildschirm zeigen", "Everything but switching on, showing the screen too")],
                [("Schülergerät ↔ Netzsegment", "Pupil device ↔ network segment"), ("mDNS, <code>_goldfish-classroom._tcp</code>", "mDNS, <code>_goldfish-classroom._tcp</code>"),
                 ("Geräte finden", "Finding the devices")],
                [("Lehrerrechner → Netzsegment", "Teacher PC → network segment"), ("Wake-on-LAN, UDP-Broadcast an Port <code>9</code>", "Wake-on-LAN, UDP broadcast to port <code>9</code>"),
                 ("Einschalten", "Switching on")],
            ]},
            "facts": [
                ("Lehrerrechner und Schülergeräte im selben Netzsegment, ohne Router oder VLAN dazwischen (mDNS, Broadcast).",
                 "Teacher PC and pupil devices in the same network segment, with no router or VLAN between them (mDNS, broadcast)."),
                ("Port <code>47100</code> nimmt nur Verbindungen aus privaten Netzen an: " + PRIVATE + ".",
                 "Port <code>47100</code> accepts connections from private networks only: " + PRIVATE + "."),
                ("Im WLAN müssen sich die Geräte direkt erreichen: Client-Isolation aus.",
                 "On Wi-Fi the devices must reach each other directly: client isolation off."),
                ("Einschalten nur per Kabel, mit Wake-on-LAN in der Firmware jedes Schülergeräts.",
                 "Switching on by cable only, with Wake-on-LAN in the firmware of every pupil device."),
                ("Last: höchstens 1 Mbit/s je offener großer Ansicht, höchstens 2 Mbit/s je Gerät beim Bildschirm zeigen.",
                 "Load: at most 1 Mbit/s per open large view, at most 2 Mbit/s per device while showing the screen."),
                ("<em>Internet gesperrt</em> lässt private Netze offen. Ein Proxy oder DNS-Server im Schulnetz umgeht die Sperre.",
                 "<em>Internet blocked</em> leaves private networks open. A proxy or DNS server inside the school network gets around the block."),
            ],
        },
        {
            "id": "drives", "eyebrow": ("Stufe 3", "Level 3"),
            "heading": ("Netzlaufwerke anderer Server und LocalSend", "Network drives of other servers and LocalSend"),
            "intro": ("Laufwerke aus <a href=\"{home}config/netdrives/\"><code>netdrives.json</code></a>, Dateien tauschen mit LocalSend.",
                      "Drives from <a href=\"{home}config/netdrives/\"><code>netdrives.json</code></a>, exchanging files with LocalSend."),
            "table": {"head": HEAD, "rows": [
                [("Gerät → SMB-Server", "Device → SMB server"), ("SMB (<code>smb://</code>)", "SMB (<code>smb://</code>)"),
                 ("Laufwerke von Windows- oder Samba-Servern", "Drives of Windows or Samba servers")],
                [("Gerät → WebDAV-Server", "Device → WebDAV server"), ("WebDAV über HTTPS (<code>davs://</code>) oder HTTP (<code>dav://</code>)", "WebDAV over HTTPS (<code>davs://</code>) or HTTP (<code>dav://</code>)"),
                 ("Cloud-Laufwerke, zum Beispiel LernSax, Nextcloud", "Cloud drives, for example LernSax, Nextcloud")],
                [("Gerät ↔ Gerät", "Device ↔ device"), ("LocalSend, TCP und UDP <code>53317</code>, Ankündigung per Multicast", "LocalSend, TCP and UDP <code>53317</code>, announcements by multicast"),
                 ("Dateien zwischen Geräten im selben Netz, auch Handys", "Files between devices in the same network, phones too")],
            ]},
            "facts": [
                ("<code>davs://</code>: Das Zertifikat wird immer geprüft und muss gültig sein.",
                 "<code>davs://</code>: the certificate is always checked and must be valid."),
                ("<code>dav://</code> ist unverschlüsselt, nur innerhalb des Schulnetzes.",
                 "<code>dav://</code> is unencrypted, only inside the school network."),
                ("LocalSend im WLAN: Client-Isolation aus. Die App Klassenraum kann LocalSend je Gerät sperren.",
                 "LocalSend on Wi-Fi: client isolation off. The app Classroom can block LocalSend per device."),
            ],
        },
        {
            "id": "server", "eyebrow": ("Stufe 4", "Level 4"),
            "heading": ("Goldfish-Schulserver", "Goldfish school server"),
            "intro": ("Der <a href=\"{server}\">Schulserver</a>: Koppeln, Konten, Ordner, Einstellungen, Geräte schalten.",
                      "The <a href=\"{server}\">school server</a>: pairing, accounts, folders, settings, switching devices."),
            "table": {"head": HEAD, "rows": [
                [("Gerät → Schulserver", "Device → school server"), ("HTTPS, TCP <code>47110</code>", "HTTPS, TCP <code>47110</code>"),
                 ("Koppeln, Inventar, Einstellungen, Anmeldung, Update-Kanal", "Pairing, inventory, settings, sign-in, update channel")],
                [("Gerät → Schulserver", "Device → school server"), ("SMB, TCP <code>445</code>", "SMB, TCP <code>445</code>"),
                 ("Eigener Ordner, Gruppen, Schule", "Own folder, groups, school")],
                [("Schulserver ↔ Netzsegment", "School server ↔ network segment"), ("mDNS, <code>_goldfish-server._tcp</code>", "mDNS, <code>_goldfish-server._tcp</code>"),
                 ("Server finden", "Finding the server")],
                [("Schulserver → Gerät", "School server → device"), ("SSH, TCP <code>47100</code>", "SSH, TCP <code>47100</code>"),
                 ("Neu starten, ausschalten, Update laden", "Restart, switch off, load update")],
                [("Schulserver → Netzsegment", "School server → network segment"), ("Wake-on-LAN, UDP-Broadcast an Port <code>9</code>", "Wake-on-LAN, UDP broadcast to port <code>9</code>"),
                 ("Einschalten", "Switching on")],
                [("Schulserver → Internet", "School server → internet"), ("HTTPS", "HTTPS"),
                 ("Container, beste.schule: <a href=\"#hosts\">Hosts</a>", "Container, beste.schule: <a href=\"#hosts\">hosts</a>")],
            ]},
            "facts": [
                ("Ports <code>47110</code> und <code>445</code> nur aus privaten Netzen.",
                 "Ports <code>47110</code> and <code>445</code> from private networks only."),
                ("Automatisch koppeln (mit <code>server.json</code>) nur im selben Netzsegment. Über Router: Name oder Adresse des Servers in der Geräte-Einrichtung eingeben.",
                 "Automatic pairing (with <code>server.json</code>) only within one network segment. Across routers: type the server's name or address in Device setup."),
                ("Ein- und ausschalten, neu starten, Update laden nur für Geräte mit einer IPv4-Adresse in einem Netz des Servers.",
                 "Switching on and off, restart and loading updates only for devices with an IPv4 address in one of the server's networks."),
                ("Ist der Server aus, arbeiten die Geräte allein weiter.",
                 "If the server is off, the devices keep working on their own."),
            ],
        },
        {
            "id": "cache", "eyebrow": ("Stufe 5", "Level 5"),
            "heading": ("Zwischenspeicher", "Caches"),
            "intro": ("Geräte mit <a href=\"{home}server/cache/\">Updates zwischenspeichern</a> halten System und Apps für die anderen bereit.",
                      "Devices with <a href=\"{home}server/cache/\">Cache updates</a> keep the system and the apps for the others."),
            "table": {"head": HEAD, "rows": [
                [("Gerät → Zwischenspeicher", "Device → cache"), ("HTTPS, TCP <code>47110</code>", "HTTPS, TCP <code>47110</code>"),
                 ("Zertifikat des Zwischenspeichers, Schlüsselprobe", "The cache's certificate, key proof")],
                [("Gerät → Zwischenspeicher", "Device → cache"), ("HTTPS, TCP <code>47111</code>", "HTTPS, TCP <code>47111</code>"),
                 ("Systemabbild und Apps", "System image and apps")],
                [("Zwischenspeicher → Schulserver", "Cache → school server"), ("HTTPS, TCP <code>47110</code>", "HTTPS, TCP <code>47110</code>"),
                 ("Anmelden für die Liste des Servers", "Announcing itself for the server's list")],
                [("Zwischenspeicher ↔ Netzsegment", "Cache ↔ network segment"), ("mDNS, <code>_goldfish-server._tcp</code>", "mDNS, <code>_goldfish-server._tcp</code>"),
                 ("Zwischenspeicher finden", "Finding caches")],
                [("Zwischenspeicher → Internet", "Cache → internet"), ("HTTPS", "HTTPS"),
                 ("Systemabbild, Apps, Container: <a href=\"#hosts\">Hosts</a>", "System image, apps, containers: <a href=\"#hosts\">hosts</a>")],
            ]},
            "facts": [
                ("Ports <code>47110</code> und <code>47111</code> nur aus privaten Netzen.",
                 "Ports <code>47110</code> and <code>47111</code> from private networks only."),
                ("Über Router: mit Schulserver bekommen die Geräte die Liste vom Server. Ohne Server findet ein Gerät Zwischenspeicher nur per mDNS oder per Adresse in der Geräte-Einrichtung.",
                 "Across routers: with a school server the devices get the list from the server. Without a server a device finds caches only by mDNS or by an address in Device setup."),
                ("Antwortet kein Zwischenspeicher, gehen die Geräte direkt ins Internet und brauchen die Hosts selbst.",
                 "If no cache answers, the devices go to the internet directly and need the hosts themselves."),
                ("Nur Systemabbild und Apps gehen über den Zwischenspeicher. Browser und andere Programme gehen direkt ins Internet.",
                 "Only the system image and the apps go through the cache. Browsers and other programs go to the internet directly."),
            ],
        },
        {
            "id": "hosts", "eyebrow": ("Internet", "Internet"),
            "heading": ("Hosts", "Hosts"),
            "intro": ("HTTPS, Port 443, ohne TLS-Inspektion. Die Liste gilt für das Abbild dieses Projekts.",
                      "HTTPS, port 443, without TLS inspection. The list is that of this project's image."),
            "table": {"head": [("Hosts", "Hosts"), ("Von", "From"), ("Wofür", "Purpose")], "rows": _internet_hosts()},
            "facts": [
                ("Mit Zwischenspeicher brauchen die Geräte diese Hosts nur, wenn kein Zwischenspeicher antwortet.",
                 "With a cache the devices need these hosts only when no cache answers."),
                ("Bei den Containern steht die Registry. Ihre Daten können von weiteren Hosts kommen, bei <code>ghcr.io</code> von <code>pkg-containers.githubusercontent.com</code>.",
                 "For the containers the registry is named. Their data can come from further hosts, for <code>ghcr.io</code> from <code>pkg-containers.githubusercontent.com</code>."),
                ("Jedes Gerät hat die Liste in <code>/usr/share/goldfish/required-hosts.json</code>. Erreicht es eine Quelle nicht, nennt die <em>Geräteinfo</em> sie mit ihren Hosts.",
                 "Every device has the list in <code>/usr/share/goldfish/required-hosts.json</code>. If it cannot reach a source, <em>Device Info</em> names it with its hosts."),
            ],
        },
    ],
}
