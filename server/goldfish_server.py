"""The school server of Goldfish OS (server/): what the service, the device
side, Device setup and the app "Schulserver" share.

A device with a role (device.json "server": true; the cache role follows in
a later stage) answers over HTTPS on port 47110 with a self-signed
certificate; the SHA-256 fingerprint of that certificate is its identity.
A device pairs once (the main password, checked by the server) and gets
its own token; from then on it talks only to a peer with exactly the
fingerprint it paired with. Certificate checks are never switched off: the
paired certificate is the only trust anchor of the connection
(CERT_REQUIRED), and the fingerprint of the certificate the peer presents
is compared before anything is sent.

The protocol (JSON in both directions, version 1):

    GET  /v1/info     {"roles": [...], "name": host name, "version": 1}
    POST /v1/pair     {"password", "device_id", "name"} -> {"token", "roles", "name"}
                      403 wrong password, 429 too many attempts (Device setup)
    POST /v1/key/...  pairing with the school's key of server.json (below)
    POST /v1/report   header "Authorization: Bearer TOKEN", body: inventory()
                      -> {"ok": true, "updates": the update channel of the
                      device's room (goldfish_update.py), "change":
                      {"address", "fingerprint"}?};
                      401 unknown token, 404 no school server role
    GET  /v1/settings header "Authorization: Bearer TOKEN" (and If-None-Match)
                      -> {"version": 1, "files": {topic: data}, "wallpaper":
                      SHA-256 or null} with an ETag; 304 unchanged, 404 the
                      server does not distribute settings, 401 unknown token
                      "files" also holds "android" (goldfish_android.py;
                      only Android tablets use it)
                      "school_key": {"school_public_key", "locked_key"?} beside
                      them is the school's key (goldfish_school_key)
    POST /v1/classroom/host-certificate {"public_key"}  header as above
                      -> {"certificate"}: the host certificate of a pupil
                      device for the name it reported, which it cannot sign
                      itself; 409 another device has that name
    GET  /v1/settings/wallpaper
                      the wallpaper of desktop.json (bytes) with an ETag

Settings distribution: with "distribute settings" switched on, the school
server hands its paired devices its own configuration files unchanged
(DISTRIBUTED; never device.json, server.json, tokens or keys): network.json
with the password of its own Wi-Fi connection, and the admin password as
admin.json with the hashes the server holds (admin's password hash of
/etc/shadow and the boot menu's PBKDF2 hash), with the main password's hash
(root) beside it, never a plain password. A device applies a changed file with goldfish-apply-setup
--package, as the page USB stick does.

Server change: the old server announces the new server's address and
certificate fingerprint in its answer to every report ("change"). A device
switches only after it reached the new server at that address, found that
fingerprint and was accepted there with its token (the new server restored
the old one's backup); otherwise it stays with the old one.

The pairing state of a device carries "kind" ("server" or "cache"): what
the paired peer is. Reports go to a peer of kind "server" only.
"""

import hashlib
import http.client
import json
import os
import re
import socket
import ssl
import subprocess

import goldfish_tablets

PORT = 47110
SERVICE_TYPE = "_goldfish-server._tcp"
PROTOCOL = 1
KINDS = ("server", "cache")

# --- On a device with a role (root) ------------------------------------------------
STATE_DIR = "/var/lib/goldfish-server"
TLS_DIR = STATE_DIR + "/tls"                  # root only
CERT = TLS_DIR + "/server.crt"
KEY = TLS_DIR + "/server.key"
FINGERPRINT_FILE = STATE_DIR + "/fingerprint"  # world-readable: Device setup shows the code
DEVICES = STATE_DIR + "/devices.json"           # root only: inventory and token hashes
SERVER_SETTINGS = STATE_DIR + "/settings.json"  # world-readable: {"distribute": bool}
CHANGE = STATE_DIR + "/change.json"             # world-readable: the announced server change
RUN_DIR = "/run/goldfish-server"
APP_LINK = RUN_DIR + "/goldfish-server-app"     # TryExec of the app's menu entry
AVAHI_SERVICE = "/etc/avahi/services/goldfish-server.service"

# --- On a paired device (root) --------------------------------------------------------
CLIENT_DIR = "/var/lib/goldfish/server"          # root only
PAIRING = CLIENT_DIR + "/pairing.json"           # kind, address, fingerprint, token
PAIRED_CERT = CLIENT_DIR + "/server.crt"         # the paired peer's certificate
STATUS = "/var/lib/goldfish/server-status.json"  # world-readable, no secrets: for Device setup
CLIENT_SETTINGS = CLIENT_DIR + "/settings.json"  # the ETag and what was applied of the server's settings

# --- What the school server distributes ----------------------------------------------
# The topics of the configuration package a school server hands out. Of
# classroom.json only what a pupil device keeps (settings_index), so that the
# classroom management works without the server (the server only adds the
# teacher permission, goldfish_server_classroom.py). Never device.json and
# server.json.
DISTRIBUTED = ("network", "apps", "desktop", "rooms", "netdrives", "classroom", "admin")
# What the backup of the school server holds: the same.
BACKED_UP = DISTRIBUTED
SHADOW = "/etc/shadow"
GRUB_USER_CFG = "/boot/grub2/user.cfg"
WIFI_CONNECTION = "/etc/NetworkManager/system-connections/goldfish-wifi.nmconnection"
# Where NetworkManager reads it from on a device that keeps it encrypted with
# its TPM (goldfish_secrets).
WIFI_RUNTIME = "/run/NetworkManager/system-connections/goldfish-wifi.nmconnection"
ADMIN_USER = "admin"
MAIN_USER = "root"
WALLPAPER_LIMIT = 21 * 1024 * 1024

# The columns of the CSV export: those of inventory.csv on the installer
# stick first, in its order ("date": the day the device was paired), then
# the further ones.
CSV_COLUMNS = ("name", "room", "number", "mac_wired", "mac_wireless", "serial", "date", "image_version",
               "last_seen", "roles", "ip_addresses", "vendor", "model", "cpu", "ram", "disk", "updates",
               *goldfish_tablets.KEYS)


class ServerError(Exception):
    """A failure with a text in English and German."""

    def __init__(self, english, german):
        super().__init__(english)
        self.english, self.german = english, german

    def text(self, german=False):
        return self.german if german else self.english


def fingerprint_of(der):
    return hashlib.sha256(der).hexdigest()


def normal_fingerprint(text):
    return re.sub(r"[:\s]", "", text or "").lower()


def short_code(fingerprint):
    """The code to compare: base32 of the first 80 bits of the fingerprint,
    in four groups of four characters. A false server would need a
    certificate with the same 80 bits; the device itself pins the full
    fingerprint."""
    import base64
    digits = base64.b32encode(bytes.fromhex(normal_fingerprint(fingerprint)[:20])).decode()
    return " ".join(digits[i:i + 4] for i in range(0, 16, 4))


def device_id():
    """A stable id of this installation, derived from the machine id."""
    try:
        with open("/etc/machine-id", encoding="ascii") as f:
            machine = f.read().strip()
    except OSError:
        machine = socket.gethostname()
    return hashlib.sha256(b"goldfish-server:" + machine.encode()).hexdigest()[:32]


def device_roles(config):
    """The roles of this device as the inventory lists them (run as root:
    server.json is readable by root only)."""
    roles = config.effective_roles(config.load_applied("device"), config.load_applied("server"))
    device = config.load_applied("device") or {}
    return [r for r in ("server", "cache") if roles[r]] + (["teacher"] if device.get("role") == "teacher" else [])


# --- The key proof ------------------------------------------------------------------------
#
# A device with server.json and the school server prove to each other that
# they hold the school's pairing key, without sending it, bound to the
# certificate the device sees in this TLS connection (its fingerprint):
#
#   device -> server  POST /v1/key/start   {"device_nonce"}
#   server -> device  {"server_nonce", "proof": mac("server", fp, dn, sn)}
#   device checks the proof (a server without the key cannot make it)
#   device -> server  POST /v1/key/finish  {"device_nonce", "server_nonce",
#                     "device_id", "name", "proof": mac("device", fp, dn, sn, id)}
#   server checks the proof and the nonce (once, for 2 minutes) -> {"token"}
#
# TLS with a pre-shared key is not used: in TLS 1.3 a PSK handshake presents
# no certificate, so it could not bind the key to the certificate that is
# pinned afterwards.

def key_mac(key, *parts):
    import base64
    import hmac
    secret = base64.b64decode(key.strip(), validate=True)
    message = "|".join(("goldfish-server-key-v1",) + parts).encode()
    return hmac.new(secret, message, "sha256").hexdigest()


# --- TLS ---------------------------------------------------------------------------------

def unreachable(address, error):
    return ServerError(f"The server {address} cannot be reached ({error}).",
                       f"Der Server {address} ist nicht erreichbar ({error}).")


def fetch_certificate(address, port=PORT, timeout=8):
    """The certificate the peer at ADDRESS presents (PEM). Only reads it:
    nothing is sent, and nothing is trusted because of it."""
    try:
        return ssl.get_server_certificate((address, port), timeout=timeout)
    except (OSError, ssl.SSLError, ValueError) as error:
        raise unreachable(address, error) from error


def pem_fingerprint(pem):
    return fingerprint_of(ssl.PEM_cert_to_DER_cert(pem))


def pinned_context(cert_pem):
    """A client context that trusts exactly the paired certificate."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    # The peer is reached by name or address; its identity is the pinned
    # certificate (verified by OpenSSL) and its fingerprint (below).
    context.check_hostname = False
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_verify_locations(cadata=cert_pem)
    return context


def not_paired_peer(address):
    return ServerError(f"{address} is not the paired server (another certificate).",
                       f"{address} ist nicht der verbundene Server (anderes Zertifikat).")


def request(address, fingerprint, cert_pem, method, path, body=None, token=None, headers=None, timeout=15,
            limit=1024 * 1024):
    """One request to the paired peer. Returns (status, headers, raw body).
    Raises ServerError if it cannot be reached or is not the paired one."""
    fingerprint = normal_fingerprint(fingerprint)
    if pem_fingerprint(cert_pem) != fingerprint:
        raise not_paired_peer(address)
    connection = http.client.HTTPSConnection(address, PORT, timeout=timeout, context=pinned_context(cert_pem))
    try:
        try:
            connection.connect()
        except ssl.SSLCertVerificationError as error:
            raise not_paired_peer(address) from error
        except (OSError, ssl.SSLError) as error:
            raise unreachable(address, error) from error
        if fingerprint_of(connection.sock.getpeercert(binary_form=True)) != fingerprint:
            raise not_paired_peer(address)
        sent = {"Content-Type": "application/json"}
        sent.update(headers or {})
        if token:
            sent["Authorization"] = "Bearer " + token
        payload = json.dumps(body).encode() if body is not None else None
        try:
            connection.request(method, path, body=payload, headers=sent)
            response = connection.getresponse()
            raw = response.read(limit + 1)
        except (OSError, http.client.HTTPException) as error:
            raise ServerError(f"The server {address} did not answer ({error}).",
                              f"Der Server {address} hat nicht geantwortet ({error}).") from error
        if len(raw) > limit:
            raise ServerError(f"The answer of {address} is too large.", f"Die Antwort von {address} ist zu groß.")
        return response.status, {k.lower(): v for k, v in response.getheaders()}, raw
    finally:
        connection.close()


def call(address, fingerprint, cert_pem, method, path, body=None, token=None, timeout=15):
    """One request with a JSON answer. Returns (status, data)."""
    status, _headers, raw = request(address, fingerprint, cert_pem, method, path, body, token, timeout=timeout)
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        data = {}
    return status, data if isinstance(data, dict) else {}


# --- Finding servers in the network (mDNS) ---------------------------------------------

def _txt(field):
    """The TXT records of avahi-browse --parsable: "a=1" "b=2"."""
    values = {}
    for item in re.findall(r'"((?:[^"\\]|\\.)*)"', field):
        if "=" in item:
            key, value = item.split("=", 1)
            values[key] = value
    return values


def discover(seconds=5):
    """Servers announced in the network: [{"name" (the device name), "host",
    "address", "roles", "room"}], from avahi-browse (resolved, IPv4 preferred). Needs
    no privileges."""
    try:
        result = subprocess.run(["avahi-browse", "--resolve", "--terminate", "--parsable", "--no-db-lookup",
                                 SERVICE_TYPE], capture_output=True, text=True, timeout=seconds + 10)
    except (OSError, subprocess.TimeoutExpired):
        return []
    found = {}
    for line in result.stdout.splitlines():
        fields = line.split(";", 9)
        # =;interface;protocol;name;type;domain;host;address;port;txt
        if len(fields) < 9 or fields[0] != "=":
            continue
        name = re.sub(r"\\(\d{3})", lambda m: chr(int(m.group(1))), fields[3])
        txt = _txt(fields[9] if len(fields) > 9 else "")
        entry = {"name": txt.get("name") or name, "host": fields[6], "address": fields[7],
                 "ipv4": fields[2] == "IPv4", "roles": [r for r in txt.get("roles", "").split(",") if r],
                 "room": txt.get("room", "")}
        if name not in found or (entry["ipv4"] and not found[name]["ipv4"]):
            found[name] = entry
    entries = sorted(found.values(), key=lambda e: e["name"])
    for entry in entries:
        entry.pop("ipv4")
    return entries


def server_address(entry):
    """The address to keep for a discovered server: its mDNS host name if
    it is the device name (NAME.local) and resolves, so that it stays right
    when the server gets another IP address; otherwise the IP address. Avahi
    may announce another host name (goldfish-2.local after a name conflict
    at the first boot), which can change at the next start."""
    host = entry.get("host") or ""
    if host and entry.get("name") and host.lower() == entry["name"].lower() + ".local":
        try:
            socket.getaddrinfo(host, PORT, type=socket.SOCK_STREAM)
            return host
        except OSError:
            pass
    return entry["address"]


# --- Inventory ---------------------------------------------------------------------------

def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def _os_release(key):
    for line in _read("/usr/lib/os-release").splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip().strip('"')
    return ""


def _macs():
    wired, wireless = [], []
    try:
        names = sorted(os.listdir("/sys/class/net"))
    except OSError:
        names = []
    for name in names:
        base = f"/sys/class/net/{name}"
        # Only real network cards (with a device), not bridges or tunnels.
        if name == "lo" or not os.path.exists(base + "/device"):
            continue
        mac = _read(base + "/address").lower()
        if not mac or mac == "00:00:00:00:00:00":
            continue
        if os.path.exists(base + "/wireless") or os.path.exists(base + "/phy80211"):
            wireless.append(mac)
        else:
            wired.append(mac)
    return " ".join(wired), " ".join(wireless)


def _ip_addresses():
    try:
        result = subprocess.run(["ip", "-json", "address", "show", "scope", "global"],
                                capture_output=True, text=True, timeout=10)
        links = json.loads(result.stdout or "[]")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return ""
    addresses = []
    for link in links:
        for info in link.get("addr_info", []):
            if info.get("local"):
                addresses.append(info["local"])
    return " ".join(addresses)


def _disk():
    """The size of the largest internal disk, for example "256 GB"."""
    best = 0
    try:
        names = os.listdir("/sys/block")
    except OSError:
        names = []
    for name in names:
        if name.startswith(("loop", "ram", "zram", "sr", "dm-", "md")):
            continue
        if _read(f"/sys/block/{name}/removable") == "1":
            continue
        try:
            best = max(best, int(_read(f"/sys/block/{name}/size") or 0) * 512)
        except ValueError:
            pass
    return f"{round(best / 1e9)} GB" if best else ""


def _ram():
    for line in _read("/proc/meminfo").splitlines():
        if line.startswith("MemTotal:"):
            return f"{int(line.split()[1]) / 1048576:.1f} GiB"
    return ""


def _cpu():
    for line in _read("/proc/cpuinfo").splitlines():
        if line.startswith("model name"):
            return " ".join(line.split(":", 1)[1].split())
    return ""


def update_channel(config):
    """The update channel this device follows (goldfish_update.py)."""
    import goldfish_update
    return goldfish_update.current(config)["channel"]


def inventory(config):
    """What a device reports: name, room and seat, its roles, MAC
    addresses, IP addresses, vendor, model, serial number, CPU, RAM, disk
    size, image version, update channel. CONFIG is goldfish_config."""
    device = config.load_applied("device") or {}
    name = socket.gethostname()
    room, number = device.get("room", ""), device.get("number", "")
    if not room and "-" in name:
        room, number = name.rsplit("-", 1)
    wired, wireless = _macs()
    return {
        "device_id": device_id(),
        "name": name,
        "room": room,
        "number": number,
        "roles": " ".join(device_roles(config)),
        "mac_wired": wired,
        "mac_wireless": wireless,
        "ip_addresses": _ip_addresses(),
        "vendor": _read("/sys/class/dmi/id/sys_vendor"),
        "model": _read("/sys/class/dmi/id/product_name"),
        "serial": _read("/sys/class/dmi/id/product_serial"),
        "cpu": _cpu(),
        "ram": _ram(),
        "disk": _disk(),
        "image_version": _os_release("GOLDFISH_VERSION"),
        "updates": update_channel(config),
    }


INVENTORY_KEYS = ("name", "room", "number", "roles", "mac_wired", "mac_wireless", "ip_addresses", "vendor",
                  "model", "serial", "cpu", "ram", "disk", "image_version", "updates")


def clean_inventory(data):
    """The inventory fields of a report as short printable texts (whatever
    else it holds is dropped). A tablet's versions are checked in
    goldfish_tablets; other devices do not have those fields."""
    if not isinstance(data, dict):
        return {}
    clean = {}
    for key in INVENTORY_KEYS:
        value = data.get(key, "")
        if not isinstance(value, str):
            value = ""
        clean[key] = "".join(ch for ch in value if ch.isprintable())[:200]
    return {**clean, **goldfish_tablets.clean(data)}


# What a spreadsheet takes for the beginning of a formula (also after spaces).
FORMULA = re.compile(r"\s*'*\s*[=+\-@\t\r\uff1d\uff0b\uff0d\uff20]")


def csv_cell(value):
    """VALUE for a CSV file: an apostrophe before what a spreadsheet would
    run as a formula. csv_value() takes it off again."""
    text = str(value)
    return "'" + text if FORMULA.match(text) else text


def csv_value(text):
    """The value of a cell that csv_cell() may have written."""
    return text[1:] if text.startswith("'") and FORMULA.match(text[1:]) else text


def csv_text(devices, separator=";"):
    """The devices as CSV (CSV_COLUMNS, CRLF line ends, as inventory.csv)."""
    import csv
    import io
    out = io.StringIO()
    writer = csv.writer(out, delimiter=separator, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    for device in devices:
        writer.writerow([csv_cell(device.get(column, "")) for column in CSV_COLUMNS])
    return out.getvalue()


# --- Settings distribution ---------------------------------------------------------

def _keyfile_unescape(text):
    """A value of a NetworkManager keyfile as text (GKeyFile escapes)."""
    out, i = [], 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            out.append({"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}.get(text[i + 1], text[i + 1]))
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def read_pairing():
    """This device's pairing (pairing.json with its token), or None. The
    file is plain or encrypted with the device's TPM (goldfish_secrets); one
    the TPM does not open counts as missing."""
    import json
    import goldfish_secrets
    try:
        data = json.loads(goldfish_secrets.read(PAIRING) or b"")
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def write_pairing(data):
    import json
    import goldfish_secrets
    os.makedirs(os.path.dirname(PAIRING), mode=0o700, exist_ok=True)
    goldfish_secrets.write(PAIRING, json.dumps(data, indent=1).encode(), 0o600)


def _keyfile_value(path, section, key):
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    current = ""
    for line in lines:
        if line.startswith("["):
            current = line.strip()
        elif current == section and line.startswith(key + "="):
            return _keyfile_unescape(line[len(key) + 1:])
    return None


def admin_hashes():
    """admin.json as the school server hands it out: the password hashes of
    admin ("password_hash") and root ("root_hash", the main password) and the
    boot menu's PBKDF2 hash (the main password too), or None. Root only."""
    hashes, boot_hash = {}, None
    try:
        with open(SHADOW, encoding="utf-8") as f:
            for line in f:
                fields = line.rstrip("\n").split(":")
                if fields[0] in (ADMIN_USER, MAIN_USER) and len(fields) > 1 and fields[1] and fields[1][0] not in "!*":
                    hashes[fields[0]] = fields[1]
    except OSError:
        pass
    if ADMIN_USER not in hashes:
        return None
    try:
        with open(GRUB_USER_CFG, encoding="ascii") as f:
            for line in f:
                if line.startswith("GRUB2_PASSWORD="):
                    boot_hash = line.split("=", 1)[1].strip()
    except OSError:
        pass
    admin = {"version": 1, "password_hash": hashes[ADMIN_USER]}
    if MAIN_USER in hashes:
        admin["root_hash"] = hashes[MAIN_USER]
    if boot_hash:
        admin["boot_hash"] = boot_hash
    return admin


def school_settings(config, topics=DISTRIBUTED):
    """The settings this school server hands out: ({topic: data}, path of
    the wallpaper or None). network.json carries the password of the
    server's own Wi-Fi connection ("" for an open network). Root only."""
    import copy
    files = {}
    wallpaper = None
    for topic in topics:
        if topic == "admin":
            data = admin_hashes()
        else:
            data = copy.deepcopy(config.load_applied(topic))
        if data is None:
            continue
        connection = WIFI_CONNECTION if os.path.exists(WIFI_CONNECTION) else WIFI_RUNTIME
        if topic == "network" and isinstance(data.get("wifi"), dict) and os.path.exists(connection):
            psk = _keyfile_value(connection, "[wifi-security]", "psk")
            data["wifi"]["password"] = psk or ""
        if topic == "desktop" and data.get("wallpaper"):
            path = os.path.join(config.CONFIG_DIR, "wallpaper.jpg")
            if os.path.isfile(path):
                data["wallpaper"] = "wallpaper.jpg"
                wallpaper = path
            else:
                data.pop("wallpaper")
        files[topic] = data
    return files, wallpaper


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def settings_index(files, wallpaper):
    """The answer of /v1/settings (bytes, the same for the same settings)
    and its ETag. The main password's hash stands beside the files, not in
    admin.json: devices and tablets take it from there. The school's key
    leaves this server only as its public half and encrypted with the admin
    password (goldfish_school_key), also beside the files."""
    index = {"version": 1, "files": files, "wallpaper": file_sha256(wallpaper) if wallpaper else None}
    if "classroom" in files:
        import goldfish_school_key as school_key
        state = school_key.state_of(files["classroom"])
        index["school_key"] = {"school_public_key": state["public"],
                               **({"locked_key": state["locked"]} if state["locked"] else {})}
        index["files"] = files = {topic: data for topic, data in files.items() if topic != "classroom"}
    if "root_hash" in files.get("admin", {}):
        admin = dict(files["admin"])
        index["root_hash"] = admin.pop("root_hash")
        index["files"] = dict(files, admin=admin)
    body = json.dumps(index, sort_keys=True, ensure_ascii=False).encode()
    return body, '"' + hashlib.sha256(body).hexdigest()[:40] + '"'


def topic_hash(topic, data, wallpaper_sha=None):
    """What a device remembers of an applied topic: a hash of its content
    (desktop.json with its wallpaper)."""
    text = json.dumps(data, sort_keys=True, ensure_ascii=False)
    if topic == "desktop" and data.get("wallpaper"):
        text += "|" + str(wallpaper_sha)
    return hashlib.sha256(text.encode()).hexdigest()


def read_world_json(path):
    """A world-readable state file of the server (settings, change) or {}."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def distributing():
    return read_world_json(SERVER_SETTINGS).get("distribute") is True


def announced_change():
    """The announced server change {"address", "fingerprint"} or None."""
    change = read_world_json(CHANGE)
    if isinstance(change.get("address"), str) and re.fullmatch(r"[0-9a-f]{64}", str(change.get("fingerprint"))):
        return {"address": change["address"], "fingerprint": change["fingerprint"]}
    return None


ADDRESS = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.:%-]{0,252}$")
