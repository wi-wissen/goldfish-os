"""The caches of the school server feature (server/): a device with the role
"cache" ("Updates zwischenspeichern") keeps the system image and the apps
for the other devices. Shared by the service (goldfish-server), the device
side (goldfish-cache-client) and Device setup.

On the cache (root):

    zot     pull-through cache of the image's registry (sync extension,
            onDemand), on 127.0.0.1:47112 only (goldfish-cache-zot.container)
    nginx   HTTPS on port 47111 (goldfish-cache-nginx.container): /v2/ to
            zot, /flathub/ and /flatpark/ a proxy_cache of the app sources
            (server/cache/nginx.conf)

Both are Podman containers (quadlets shipped in the image, pinned by digest
in server/containers.lock); their images are pulled when the role is
switched on, never before. State in /var/lib/goldfish-server/cache/, the
cached data in /var/cache/goldfish-server/.

The cache's own certificate on port 47111: Flatpak reads the summary of a
remote with its own HTTP code, which only trusts the system's trust store
(ostree's tls-ca-path is not used there), and bootc's registry client
checks the host name. So port 47111 has a certificate of its own, separate
from the device's identity certificate on port 47110: self-signed, not a
CA (basicConstraints CA:FALSE, extendedKeyUsage serverAuth), valid only
for the cache's own names (NAME.local, NAME) and its current IP addresses;
it is made again (same key) when they change. Its private key stays root's.
A device gets it over the pinned connection to port 47110 (GET /v1/cache),
so the identity fingerprint vouches for it, and puts exactly this
certificate into its trust anchors (a p11-kit object in
/etc/pki/ca-trust/source/) and /etc/containers/certs.d/. As it is no CA, it
can vouch for nothing but the cache's own names.

The protocol additions (JSON, see goldfish_server.py for the rest):

    GET  /v1/cache            on a cache: {"name", "room", "port", "certificate"};
                              404 without the cache role
    POST /v1/caches/announce  on the school server, from a paired cache (token):
                              {"address", "fingerprint", "room", "name"}
    GET  /v1/caches           on the school server, for a paired device (token):
                              {"caches": [{"name", "address", "fingerprint", "room"}]}
"""

import hashlib
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess

import goldfish_server as gs

CACHE_PORT = 47111
ZOT_PORT = 47112

# --- On the cache (root) ------------------------------------------------------------------
CACHE_STATE = gs.STATE_DIR + "/cache"                 # configuration of the containers
CACHE_TLS = gs.TLS_DIR                                # root only
CACHE_CERT = CACHE_TLS + "/cache.crt"
CACHE_KEY = CACHE_TLS + "/cache.key"
CACHE_DATA = "/var/cache/goldfish-server"
APPS_DATA = CACHE_DATA + "/apps"                      # nginx's proxy_cache
IMAGE_DATA = CACHE_DATA + "/image"                    # zot's storage
CACHE_STATUS = gs.STATE_DIR + "/cache-status.json"    # world-readable: Device setup shows it
CACHES_ON_SERVER = gs.STATE_DIR + "/caches.json"      # on the school server: the announced caches (world-readable)
TEMPLATES = "/usr/share/goldfish-server/cache"
UNITS = ("goldfish-cache-zot.service", "goldfish-cache-nginx.service")
NGINX_UID = 101  # the user "nginx" of the nginx image: its workers write the app cache

# The app sources: remote name, origin URL, path on the cache.
SOURCES = (("flathub", "https://dl.flathub.org/repo/", "flathub"),
           ("flatpark", "https://dl.flatpark.org/", "flatpark"))
# The registry and repository of the system image (IMAGE of school.env).
DEFAULT_IMAGE = "ghcr.io/wi-wissen/goldfish-os"

# --- On a device (root) -------------------------------------------------------------------
CACHES = gs.CLIENT_DIR + "/caches.json"               # root only: the caches this device trusts
DEVICE_CACHE_STATUS = "/var/lib/goldfish/cache-status.json"  # world-readable, no secrets
REGISTRIES_CONF = "/etc/containers/registries.conf.d/50-goldfish-cache.conf"
CERTS_D = "/etc/containers/certs.d"
# The trust anchors: one p11-kit object per cache. Fedora's update-ca-trust
# puts only anchors of the category "authority" into the TLS bundle, and a
# certificate that is no CA gets the category "other entry" when it lies
# in anchors/ as plain PEM; the p11-kit object names the category
# explicitly. The certificate itself stays CA:FALSE, so OpenSSL refuses it
# as the issuer of any other certificate.
ANCHORS = "/etc/pki/ca-trust/source"
ANCHOR_PREFIX = "goldfish-cache-"
ANCHOR_HEADER = ("[p11-kit-object-v1]\nclass: certificate\ncertificate-category: authority\n"
                 "trusted: true\n")


def write_text(path, text, mode=0o644):
    """Write PATH atomically; True if its content changed."""
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                os.chmod(path, mode)
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(path + ".new", mode)
    os.replace(path + ".new", path)
    return True


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def image_repository():
    """(registry, repository) of the system image, from IMAGE in school.env."""
    image = DEFAULT_IMAGE
    try:
        with open("/usr/share/goldfish/school.env", encoding="utf-8") as f:
            for line in f:
                if line.startswith("IMAGE="):
                    image = line.split("=", 1)[1].strip().strip('"').lower() or image
    except OSError:
        pass
    registry, _, repository = image.partition("/")
    return registry, repository


# --- The cache's certificate (port 47111) --------------------------------------------------

def own_names():
    """The names and addresses the cache's certificate is valid for."""
    host = socket.gethostname()
    names = [f"DNS:{host}.local", f"DNS:{host}"]
    try:
        result = subprocess.run(["ip", "-json", "address", "show", "scope", "global"],
                                capture_output=True, text=True, timeout=10)
        links = json.loads(result.stdout or "[]")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        links = []
    addresses = set()
    for link in links:
        if link.get("ifname", "").startswith(("podman", "veth", "docker")):
            continue
        for info in link.get("addr_info", []):
            try:
                addresses.add(str(ipaddress.ip_address(info.get("local", ""))))
            except ValueError:
                pass
    return names + [f"IP:{a}" for a in sorted(addresses)]


def certificate_names(pem):
    """The subjectAltName entries of a certificate, as openssl prints them
    ("DNS:x", "IP:y"), sorted."""
    result = subprocess.run(["openssl", "x509", "-noout", "-ext", "subjectAltName"],
                            input=pem, capture_output=True, text=True)
    text = result.stdout.split("\n", 1)[1] if "\n" in result.stdout else ""
    names = []
    for item in text.replace("\n", ",").split(","):
        item = item.strip().replace("IP Address:", "IP:")
        if item:
            names.append(item)
    return sorted(names)


def ensure_cache_certificate():
    """The certificate of port 47111: made with a key of its own when the
    role is switched on, made again with the same key when the names or
    addresses change. Returns True if it changed."""
    os.makedirs(CACHE_TLS, mode=0o700, exist_ok=True)
    os.chmod(CACHE_TLS, 0o700)
    if not os.path.exists(CACHE_KEY):
        old = os.umask(0o077)
        try:
            subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256",
                            "-out", CACHE_KEY + ".new"], check=True, capture_output=True)
        finally:
            os.umask(old)
        os.replace(CACHE_KEY + ".new", CACHE_KEY)
    os.chmod(CACHE_KEY, 0o600)
    wanted = own_names()
    try:
        with open(CACHE_CERT, encoding="ascii") as f:
            if certificate_names(f.read()) == sorted(wanted):
                return False
    except OSError:
        pass
    old = os.umask(0o077)
    try:
        subprocess.run(["openssl", "req", "-new", "-x509", "-key", CACHE_KEY, "-days", "36500",
                        "-subj", f"/CN={socket.gethostname()}.local",
                        "-addext", "subjectAltName=" + ",".join(wanted),
                        "-addext", "basicConstraints=critical,CA:FALSE",
                        "-addext", "keyUsage=critical,digitalSignature",
                        "-addext", "extendedKeyUsage=serverAuth",
                        "-out", CACHE_CERT + ".new"], check=True, capture_output=True)
    finally:
        os.umask(old)
    os.chmod(CACHE_CERT + ".new", 0o644)
    os.replace(CACHE_CERT + ".new", CACHE_CERT)
    return True


def cache_certificate():
    with open(CACHE_CERT, encoding="ascii") as f:
        return f.read()


# --- The containers ----------------------------------------------------------------------

def resolver():
    """The name servers of the host for nginx (it resolves the origins at
    request time, so that it starts without internet)."""
    servers = []
    try:
        with open("/etc/resolv.conf", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 2 and parts[0] == "nameserver":
                    try:
                        address = ipaddress.ip_address(parts[1].split("%")[0])
                    except ValueError:
                        continue
                    servers.append(f"[{address}]" if address.version == 6 else str(address))
    except OSError:
        pass
    return " ".join(servers) or "127.0.0.53"


def ipv6_available():
    try:
        socket.socket(socket.AF_INET6, socket.SOCK_STREAM).close()
        return True
    except OSError:
        return False


def max_size():
    """At most half of the file system for the app cache."""
    os.makedirs(CACHE_DATA, exist_ok=True)
    stat = os.statvfs(CACHE_DATA)
    return f"{max(5, stat.f_blocks * stat.f_frsize // 2 // 2 ** 30)}g"


def write_configs(templates=TEMPLATES):
    """nginx.conf and zot.json for the containers. Returns True if one changed."""
    os.makedirs(CACHE_STATE, mode=0o755, exist_ok=True)
    for path in (APPS_DATA, IMAGE_DATA):
        os.makedirs(path, mode=0o700, exist_ok=True)
    os.chown(APPS_DATA, NGINX_UID, NGINX_UID)
    os.chmod(CACHE_DATA, 0o755)
    with open(os.path.join(templates, "nginx.conf"), encoding="utf-8") as f:
        nginx = f.read()
    listen = f"listen {CACHE_PORT} ssl;" + (f"\n        listen [::]:{CACHE_PORT} ssl;" if ipv6_available() else "")
    origins = {source: origin for source, origin, _path in SOURCES}
    nginx = (nginx.replace("@RESOLVER@", resolver()).replace("@MAX_SIZE@", max_size())
             .replace("@LISTEN@", listen).replace("@ORIGIN_FLATHUB@", origins["flathub"])
             .replace("@ORIGIN_FLATPARK@", origins["flatpark"]))
    registry, repository = image_repository()
    with open(os.path.join(templates, "zot.json"), encoding="utf-8") as f:
        zot = json.load(f)
    sync = zot["extensions"]["sync"]["registries"][0]
    sync["urls"] = [f"https://{registry}"]
    sync["content"] = [{"prefix": repository}]
    changed = write_text(CACHE_STATE + "/nginx.conf", nginx)
    changed |= write_text(CACHE_STATE + "/zot.json", json.dumps(zot, indent=2) + "\n")
    return changed


def systemctl(*args):
    return subprocess.run(["systemctl", *args], capture_output=True, text=True)


def start(log=print):
    """Switch the cache on: certificate, configuration, both containers
    (their images are pulled now if they are not there yet)."""
    cert_changed = ensure_cache_certificate()
    changed = write_configs() or cert_changed
    for unit in UNITS:
        active = systemctl("is-active", unit).stdout.strip() == "active"
        result = systemctl("restart" if changed and active else "start", "--no-block", unit)
        if result.returncode != 0:
            log(f"Could not start {unit}: {result.stderr.strip()}")
    log("Cache switched on (zot and nginx, port 47111).")


def refresh(log=print):
    """Periodically on the cache: a new certificate when the names or
    addresses changed (nginx is restarted for it)."""
    if ensure_cache_certificate():
        log("The cache's certificate was made again for new names or addresses.")
        systemctl("restart", "--no-block", "goldfish-cache-nginx.service")


def stop(log=print):
    """Switch the cache off; its data stays."""
    for unit in UNITS:
        systemctl("stop", "--no-block", unit)
    try:
        os.remove(CACHE_STATUS)
    except FileNotFoundError:
        pass


def disk_usage(path):
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_blocks * 512
            except OSError:
                pass
    return total


def write_status():
    """Used and free space of the cache, world-readable for Device setup."""
    os.makedirs(CACHE_DATA, exist_ok=True)
    stat = os.statvfs(CACHE_DATA)
    data = {"used": disk_usage(CACHE_DATA), "free": stat.f_bavail * stat.f_frsize,
            "image": disk_usage(IMAGE_DATA), "apps": disk_usage(APPS_DATA)}
    write_text(CACHE_STATUS, json.dumps(data) + "\n")
    return data


# --- On the school server: the list of caches -----------------------------------------------

def announced_caches():
    data = read_json(CACHES_ON_SERVER, {})
    return data if isinstance(data, dict) else {}


def announce(device_id, entry):
    """Keep a cache that announced itself (a paired device): checked by
    the caller. ENTRY: name, address, fingerprint, room."""
    data = announced_caches()
    data[device_id] = entry
    fd = os.open(CACHES_ON_SERVER + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(CACHES_ON_SERVER + ".new", CACHES_ON_SERVER)


def withdraw(device_id):
    data = announced_caches()
    if data.pop(device_id, None) is not None:
        fd = os.open(CACHES_ON_SERVER + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        os.replace(CACHES_ON_SERVER + ".new", CACHES_ON_SERVER)


def clean_entry(data):
    """A cache entry as the school server keeps and hands it out."""
    if not isinstance(data, dict):
        return None
    entry = {}
    for key in ("name", "address", "fingerprint", "room"):
        value = data.get(key, "")
        if not isinstance(value, str):
            return None
        entry[key] = "".join(ch for ch in value if ch.isprintable())[:200]
    entry["fingerprint"] = gs.normal_fingerprint(entry["fingerprint"])
    if not re.fullmatch(r"[0-9a-f]{64}", entry["fingerprint"]) or not entry["address"]:
        return None
    entry["room"] = entry["room"].strip().lower()
    return entry


# --- On a device: order, trust and the files for bootc ----------------------------------------

def ordered(caches, room):
    """The caches in the order a device uses them: its own room first,
    then the others (by name)."""
    room = (room or "").strip().lower()
    return sorted(caches, key=lambda c: (not (room and c.get("room") == room), c.get("name", ""), c["address"]))


def host_port(address):
    host = address
    try:
        if ipaddress.ip_address(address).version == 6:
            host = f"[{address}]"
    except ValueError:
        pass
    return f"{host}:{CACHE_PORT}"


def anchor_name(cache):
    return f"{ANCHOR_PREFIX}{cache['fingerprint'][:16]}.p11-kit"


def apply_trust(caches, registry, repository, log=print):
    """Write what makes bootc and Flatpak use the caches: the trust
    anchors (exactly each cache's own certificate), the certificates for
    containers (certs.d/HOST:47111/ca.crt) and the registries.conf.d file
    naming the caches as mirrors of the image's repository in this order.
    Removes what belongs to caches no longer in CACHES. Returns True if
    the trust store changed."""
    usable = [c for c in caches if c.get("certificate")]
    anchors_changed = False
    wanted_anchors = set()
    os.makedirs(ANCHORS, exist_ok=True)
    for cache in usable:
        name = anchor_name(cache)
        wanted_anchors.add(name)
        anchors_changed |= write_text(os.path.join(ANCHORS, name), ANCHOR_HEADER + cache["certificate"])
    for name in os.listdir(ANCHORS):
        if name.startswith(ANCHOR_PREFIX) and name not in wanted_anchors:
            os.remove(os.path.join(ANCHORS, name))
            anchors_changed = True
            log(f"Removed the trust anchor {name}.")
    if anchors_changed:
        subprocess.run(["update-ca-trust", "extract"], check=False)

    # Certificates for bootc (containers/image), one directory per cache.
    wanted_dirs = set()
    os.makedirs(CERTS_D, exist_ok=True)
    for cache in usable:
        directory = os.path.join(CERTS_D, host_port(cache["address"]))
        wanted_dirs.add(directory)
        write_text(os.path.join(directory, "ca.crt"), cache["certificate"])
        write_text(os.path.join(directory, ".goldfish-cache"), cache["fingerprint"] + "\n")
    for name in os.listdir(CERTS_D):
        directory = os.path.join(CERTS_D, name)
        if os.path.exists(os.path.join(directory, ".goldfish-cache")) and directory not in wanted_dirs:
            shutil.rmtree(directory, ignore_errors=True)

    if usable:
        mirrors = "".join(f'\n[[registry.mirror]]\nlocation = "{host_port(c["address"])}/{repository}"\n'
                          for c in usable)
        text = (f"# Written by goldfish-cache-client: the school's caches in the order this device\n"
                f"# uses them (its own room first); bootc falls back to the registry.\n"
                f'[[registry]]\nprefix = "{registry}/{repository}"\nlocation = "{registry}/{repository}"\n'
                + mirrors)
        write_text(REGISTRIES_CONF, text)
    else:
        try:
            os.remove(REGISTRIES_CONF)
        except FileNotFoundError:
            pass
    return anchors_changed


def tls_context(certificate):
    """A client context that trusts exactly CERTIFICATE (with host name
    check), for asking a cache whether it answers."""
    import ssl
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_verify_locations(cadata=certificate)
    return context


def answers(cache, timeout=4):
    """True if the cache's nginx answers on port 47111 with its certificate."""
    import http.client
    if not cache.get("certificate"):
        return False
    host = cache["address"]
    connection = http.client.HTTPSConnection(host, CACHE_PORT, timeout=timeout,
                                             context=tls_context(cache["certificate"]))
    try:
        connection.request("GET", "/status")
        response = connection.getresponse()
        return response.status == 200 and response.read(64).startswith(b"goldfish-cache")
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()

