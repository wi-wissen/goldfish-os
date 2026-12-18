"""The school server of Goldfish OS (server/): what the service, the device
side, Device setup and the app "Schulserver" share.

A device with a role (device.json "server": true; the cache role follows in
a later stage) answers over HTTPS on port 47110 with a self-signed
certificate; the SHA-256 fingerprint of that certificate is its identity.
A device pairs once (the admin password, checked by the server) and gets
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
                      -> {"ok": true}; 401 unknown token, 404 no school server role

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
RUN_DIR = "/run/goldfish-server"
APP_LINK = RUN_DIR + "/goldfish-server-app"     # TryExec of the app's menu entry
AVAHI_SERVICE = "/etc/avahi/services/goldfish-server.service"

# --- On a paired device (root) --------------------------------------------------------
CLIENT_DIR = "/var/lib/goldfish/server"          # root only
PAIRING = CLIENT_DIR + "/pairing.json"           # kind, address, fingerprint, token
PAIRED_CERT = CLIENT_DIR + "/server.crt"         # the paired peer's certificate
STATUS = "/var/lib/goldfish/server-status.json"  # world-readable, no secrets: for Device setup

# The columns of the CSV export: those of inventory.csv on the installer
# stick first, in its order ("date": the day the device was paired), then
# the further ones.
CSV_COLUMNS = ("name", "room", "number", "mac_wired", "mac_wireless", "serial", "date", "image_version",
               "last_seen", "roles", "ip_addresses", "vendor", "model", "cpu", "ram", "disk")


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


def call(address, fingerprint, cert_pem, method, path, body=None, token=None, timeout=15):
    """One request to the paired peer. Returns (status, data). Raises
    ServerError if it cannot be reached or is not the paired one."""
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
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        payload = json.dumps(body).encode() if body is not None else None
        try:
            connection.request(method, path, body=payload, headers=headers)
            response = connection.getresponse()
            raw = response.read(1024 * 1024)
        except (OSError, http.client.HTTPException) as error:
            raise ServerError(f"The server {address} did not answer ({error}).",
                              f"Der Server {address} hat nicht geantwortet ({error}).") from error
        try:
            data = json.loads(raw) if raw else {}
        except ValueError:
            data = {}
        return response.status, data
    finally:
        connection.close()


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


def inventory(config):
    """What a device reports: name, room and seat, its roles, MAC
    addresses, IP addresses, vendor, model, serial number, CPU, RAM, disk
    size, image version. CONFIG is goldfish_config."""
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
    }


INVENTORY_KEYS = ("name", "room", "number", "roles", "mac_wired", "mac_wireless", "ip_addresses", "vendor",
                  "model", "serial", "cpu", "ram", "disk", "image_version")


def clean_inventory(data):
    """The inventory fields of a report as short printable texts (whatever
    else it holds is dropped)."""
    if not isinstance(data, dict):
        return {}
    clean = {}
    for key in INVENTORY_KEYS:
        value = data.get(key, "")
        if not isinstance(value, str):
            value = ""
        clean[key] = "".join(ch for ch in value if ch.isprintable())[:200]
    return clean


def csv_text(devices, separator=";"):
    """The devices as CSV (CSV_COLUMNS, CRLF line ends, as inventory.csv)."""
    import csv
    import io
    out = io.StringIO()
    writer = csv.writer(out, delimiter=separator, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    for device in devices:
        writer.writerow([device.get(column, "") for column in CSV_COLUMNS])
    return out.getvalue()
